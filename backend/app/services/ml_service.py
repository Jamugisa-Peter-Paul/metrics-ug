from __future__ import annotations
from typing import Optional, List, Dict, Any, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.dataset_service import DatasetService
from app.models.dataset import Dataset
from app.core.config import settings
import os
import uuid

import pandas as pd
import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split, GridSearchCV, cross_val_score
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler, PolynomialFeatures
from sklearn.metrics import mean_squared_error, r2_score, accuracy_score, f1_score, precision_score, recall_score, mean_absolute_error
from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge, Lasso
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier, GradientBoostingRegressor, GradientBoostingClassifier
from sklearn.tree import DecisionTreeRegressor, DecisionTreeClassifier
from sklearn.neighbors import KNeighborsRegressor, KNeighborsClassifier
from sklearn.svm import SVR, SVC
import joblib

try:
    import xgboost as xgb
    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False


class MLService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.dataset_service = DatasetService(db)
        self.artifact_dir = os.path.join(settings.UPLOAD_DIR, "ml")
        os.makedirs(self.artifact_dir, exist_ok=True)

    async def _read_dataset(self, dataset_id: int, sample_rows: Optional[int] = None) -> pd.DataFrame:
        ds = await self.dataset_service.get_access_checked(dataset_id, None)
        if not ds:
            raise ValueError("Dataset not found or not accessible")
        ver = await self.dataset_service._latest_version(ds)
        if not ver or not ver.file_path:
            raise ValueError("Dataset file not available")
        # naive format detection (CSV assumed)
        fp = ver.file_path
        try:
            if sample_rows:
                return pd.read_csv(fp, nrows=sample_rows)
            else:
                return pd.read_csv(fp)
        except Exception as e:
            raise ValueError(f"Failed to read CSV: {e}")

    @staticmethod
    def _infer_types(df: pd.DataFrame) -> Dict[str, str]:
        types: Dict[str, str] = {}
        for col in df.columns:
            s = df[col]
            if np.issubdtype(s.dtype, np.number):
                types[col] = "numeric"
            elif np.issubdtype(s.dtype, np.bool_):
                types[col] = "boolean"
            elif np.issubdtype(s.dtype, np.datetime64):
                types[col] = "datetime"
            else:
                # treat as categorical/text based on cardinality
                uniq = s.dropna().astype(str).nunique()
                types[col] = "categorical" if uniq <= max(50, int(0.2 * len(s))) else "text"
        return types

    async def profile(self, dataset_id: int, sample_rows: Optional[int] = 5000):
        """Enhanced profiling with outlier detection"""
        df = await self._read_dataset(dataset_id, sample_rows)
        types = self._infer_types(df)

        missing_percents: Dict[str, float] = {}
        for col in df.columns:
            miss = df[col].isna().sum()
            missing_percents[col] = float(miss) / max(1, len(df))

        numeric_stats: Dict[str, Dict[str, float]] = {}
        categorical_stats: Dict[str, Dict[str, Any]] = {}
        outlier_stats: Dict[str, Dict[str, Any]] = {}
        numeric_cols = [c for c, t in types.items() if t == "numeric"]

        for col, t in types.items():
            s = df[col]
            if t == "numeric":
                q = s.quantile([0.25, 0.5, 0.75])
                numeric_stats[col] = {
                    "mean": float(s.mean()),
                    "median": float(s.median()),
                    "std": float(s.std() if s.std() == s.std() else 0.0),
                    "min": float(s.min()),
                    "max": float(s.max()),
                    "q1": float(q.get(0.25, np.nan)),
                    "q3": float(q.get(0.75, np.nan)),
                }
                
                # Outlier detection using IQR and Z-score
                outliers_info = self._detect_outliers(s)
                outlier_stats[col] = outliers_info
                
            elif t == "categorical":
                vc = s.astype(str).value_counts(dropna=True)
                top = [{"value": str(idx), "count": int(cnt)} for idx, cnt in vc.head(10).items()]
                categorical_stats[col] = {"unique": int(s.astype(str).nunique()), "top_values": top}

        correlations: List[Dict[str, float]] = []
        if len(numeric_cols) >= 2:
            corr = df[numeric_cols].corr(numeric_only=True)
            # pick top 10 absolute correlations
            for i, a in enumerate(numeric_cols):
                for j, b in enumerate(numeric_cols):
                    if j <= i:
                        continue
                    r = float(corr.loc[a, b])
                    if np.isfinite(r):
                        correlations.append({"a": a, "b": b, "r": r})
            correlations.sort(key=lambda x: abs(x["r"]), reverse=True)
            correlations = correlations[:20]

        schema = [{"name": c, "dtype": types[c]} for c in df.columns]
        return {
            "schema": schema,
            "missing_percents": missing_percents,
            "numeric_stats": numeric_stats,
            "categorical_stats": categorical_stats,
            "correlations": correlations,
            "outlier_stats": outlier_stats,  # NEW: Outlier information
        }

    @staticmethod
    def _detect_outliers(series: pd.Series) -> Dict[str, Any]:
        """
        Detect outliers using both IQR and Z-score methods.
        Returns statistics about outliers.
        """
        s = series.dropna()
        if len(s) == 0:
            return {"method": "none", "count": 0, "percentage": 0.0}
        
        # IQR method
        Q1 = s.quantile(0.25)
        Q3 = s.quantile(0.75)
        IQR = Q3 - Q1
        lower_bound = Q1 - 1.5 * IQR
        upper_bound = Q3 + 1.5 * IQR
        iqr_outliers = (s < lower_bound) | (s > upper_bound)
        iqr_count = int(iqr_outliers.sum())
        
        # Z-score method (values with |z| > 3)
        mean = s.mean()
        std = s.std()
        if std > 0:
            z_scores = np.abs((s - mean) / std)
            zscore_outliers = z_scores > 3
            zscore_count = int(zscore_outliers.sum())
        else:
            zscore_count = 0
            zscore_outliers = pd.Series([False] * len(s))
        
        # Combined (either method flags as outlier)
        combined_outliers = iqr_outliers | zscore_outliers
        combined_count = int(combined_outliers.sum())
        
        return {
            "iqr": {
                "count": iqr_count,
                "percentage": float(iqr_count / len(s) * 100),
                "lower_bound": float(lower_bound),
                "upper_bound": float(upper_bound),
            },
            "zscore": {
                "count": zscore_count,
                "percentage": float(zscore_count / len(s) * 100),
                "threshold": 3.0,
            },
            "combined": {
                "count": combined_count,
                "percentage": float(combined_count / len(s) * 100),
            },
            "recommendation": "remove" if combined_count / len(s) > 0.05 else "keep"
        }

    async def train(self, dataset_id: int, target: str, test_size: float = 0.2, random_state: int = 42, task: Optional[str] = None):
        """Original train method - trains basic models"""
        df = await self._read_dataset(dataset_id, None)
        if target not in df.columns:
            raise ValueError("Target column not found")
        X = df.drop(columns=[target])
        y = df[target]

        types = self._infer_types(X)
        numeric_cols = [c for c, t in types.items() if t == "numeric"]
        categorical_cols = [c for c, t in types.items() if t == "categorical"]

        # determine task if not provided
        if task is None:
            if np.issubdtype(y.dtype, np.number) and y.nunique() > 10:
                task = "regression"
            else:
                task = "classification"

        num_transformer = Pipeline(steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ])
        cat_transformer = Pipeline(steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore")),
        ])

        preprocessor = ColumnTransformer(
            transformers=[
                ("num", num_transformer, numeric_cols),
                ("cat", cat_transformer, categorical_cols),
            ],
            remainder="drop",
        )

        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=test_size, random_state=random_state, stratify=y if task == "classification" else None)

        rankings: List[Dict[str, Any]] = []

        if task == "regression":
            # Linear Regression
            lr = Pipeline(steps=[("prep", preprocessor), ("model", LinearRegression())])
            lr.fit(X_train, y_train)
            y_pred = lr.predict(X_test)
            rankings.append({
                "name": "LinearRegression",
                "params": {},
                "metrics": {"rmse": float(np.sqrt(mean_squared_error(y_test, y_pred))), "r2": float(r2_score(y_test, y_pred))},
                "estimator": lr,
            })

            # RandomForestRegressor grid
            rf = Pipeline(steps=[("prep", preprocessor), ("model", RandomForestRegressor(random_state=random_state))])
            grid = {"model__n_estimators": [100, 200], "model__max_depth": [None, 10]}
            rf_cv = GridSearchCV(rf, grid, cv=3, n_jobs=1)
            rf_cv.fit(X_train, y_train)
            y_pred = rf_cv.best_estimator_.predict(X_test)
            rankings.append({
                "name": "RandomForestRegressor",
                "params": rf_cv.best_params_,
                "metrics": {"rmse": float(np.sqrt(mean_squared_error(y_test, y_pred))), "r2": float(r2_score(y_test, y_pred))},
                "estimator": rf_cv.best_estimator_,
            })

            # choose best by RMSE (lower better)
            best = sorted(rankings, key=lambda r: r["metrics"]["rmse"]) [0]
        else:
            # Classification
            # LogisticRegression
            logit = Pipeline(steps=[("prep", preprocessor), ("model", LogisticRegression(max_iter=500))])
            grid_logit = {"model__solver": ["lbfgs", "liblinear"]}
            logit_cv = GridSearchCV(logit, grid_logit, cv=3, n_jobs=1)
            logit_cv.fit(X_train, y_train)
            y_pred = logit_cv.best_estimator_.predict(X_test)
            rankings.append({
                "name": "LogisticRegression",
                "params": logit_cv.best_params_,
                "metrics": {"accuracy": float(accuracy_score(y_test, y_pred)), "f1_macro": float(f1_score(y_test, y_pred, average="macro"))},
                "estimator": logit_cv.best_estimator_,
            })

            # RandomForestClassifier
            rfc = Pipeline(steps=[("prep", preprocessor), ("model", RandomForestClassifier(random_state=random_state))])
            grid_rfc = {"model__n_estimators": [100, 200], "model__max_depth": [None, 10]}
            rfc_cv = GridSearchCV(rfc, grid_rfc, cv=3, n_jobs=1)
            rfc_cv.fit(X_train, y_train)
            y_pred = rfc_cv.best_estimator_.predict(X_test)
            rankings.append({
                "name": "RandomForestClassifier",
                "params": rfc_cv.best_params_,
                "metrics": {"accuracy": float(accuracy_score(y_test, y_pred)), "f1_macro": float(f1_score(y_test, y_pred, average="macro"))},
                "estimator": rfc_cv.best_estimator_,
            })

            # choose best by F1 macro (higher better)
            best = sorted(rankings, key=lambda r: r["metrics"]["f1_macro"], reverse=True) [0]

        # Feature importances when available
        feature_names: List[str] = []
        try:
            # Get transformed feature names from ColumnTransformer
            feature_names = list(best["estimator"].named_steps["prep"].get_feature_names_out())
        except Exception:
            # fallback to raw column names
            feature_names = list(numeric_cols) + list(categorical_cols)

        importances: List[Dict[str, float]] = []
        model = best["estimator"].named_steps["model"]
        try:
            if hasattr(model, "feature_importances_"):
                vals = list(model.feature_importances_)
                for i, nm in enumerate(feature_names[: len(vals)]):
                    importances.append({"feature": nm, "importance": float(vals[i])})
            elif hasattr(model, "coef_"):
                coefs = model.coef_
                arr = coefs[0] if hasattr(coefs, "shape") and len(coefs.shape) > 1 else coefs
                vals = list(np.abs(arr))
                for i, nm in enumerate(feature_names[: len(vals)]):
                    importances.append({"feature": nm, "importance": float(vals[i])})
        except Exception:
            pass

        # Persist artifact
        artifact_id = str(uuid.uuid4())
        artifact_path = os.path.join(self.artifact_dir, f"{artifact_id}.pkl")
        joblib.dump(best["estimator"], artifact_path)
        artifact_url = f"{settings.API_V1_STR}/ml/artifacts/{artifact_id}"

        # shape response
        best_public = {"name": best["name"], "params": best["params"], "metrics": best["metrics"]}
        rankings_public = [{"name": r["name"], "params": r["params"], "metrics": r["metrics"]} for r in rankings]
        importances.sort(key=lambda x: x["importance"], reverse=True)

        return {
            "task": task,
            "target": target,
            "best_model": best_public,
            "rankings": rankings_public,
            "feature_importances": importances,
            "artifact_id": artifact_id,
            "artifact_url": artifact_url,
        }

    async def automl_train(
        self,
        dataset_id: int,
        target: str,
        test_size: float = 0.2,
        random_state: int = 42,
        task: Optional[str] = None,
        feature_engineering: bool = True,
        cv_folds: int = 3,
    ):
        """
        AutoML training method - trains multiple algorithms with comprehensive hyperparameter search
        Returns detailed comparison of all models with cross-validation scores
        """
        df = await self._read_dataset(dataset_id, None)
        if target not in df.columns:
            raise ValueError("Target column not found")
        
        X = df.drop(columns=[target])
        y = df[target]

        types = self._infer_types(X)
        numeric_cols = [c for c, t in types.items() if t == "numeric"]
        categorical_cols = [c for c, t in types.items() if t == "categorical"]

        # Auto-detect task
        if task is None:
            if np.issubdtype(y.dtype, np.number) and y.nunique() > 10:
                task = "regression"
            else:
                task = "classification"

        # Build preprocessing pipeline
        num_transformer = Pipeline(steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ])
        cat_transformer = Pipeline(steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ])

        preprocessor = ColumnTransformer(
            transformers=[
                ("num", num_transformer, numeric_cols),
                ("cat", cat_transformer, categorical_cols),
            ],
            remainder="drop",
        )

        # Train/test split
        if task == "classification":
            # Check if stratification is possible
            try:
                X_train, X_test, y_train, y_test = train_test_split(
                    X, y, test_size=test_size, random_state=random_state, stratify=y
                )
            except ValueError:
                # Fallback if stratification fails
                X_train, X_test, y_train, y_test = train_test_split(
                    X, y, test_size=test_size, random_state=random_state
                )
        else:
            X_train, X_test, y_train, y_test = train_test_split(
                X, y, test_size=test_size, random_state=random_state
            )

        rankings: List[Dict[str, Any]] = []

        if task == "regression":
            # Define models and parameter grids for regression
            models_config = [
                {
                    "name": "LinearRegression",
                    "model": LinearRegression(),
                    "params": {}
                },
                {
                    "name": "Ridge",
                    "model": Ridge(),
                    "params": {"model__alpha": [0.1, 1.0, 10.0]}
                },
                {
                    "name": "Lasso",
                    "model": Lasso(max_iter=2000),
                    "params": {"model__alpha": [0.1, 1.0, 10.0]}
                },
                {
                    "name": "DecisionTreeRegressor",
                    "model": DecisionTreeRegressor(random_state=random_state),
                    "params": {"model__max_depth": [5, 10, None], "model__min_samples_split": [2, 5]}
                },
                {
                    "name": "RandomForestRegressor",
                    "model": RandomForestRegressor(random_state=random_state),
                    "params": {"model__n_estimators": [50, 100, 200], "model__max_depth": [10, 20, None]}
                },
                {
                    "name": "GradientBoostingRegressor",
                    "model": GradientBoostingRegressor(random_state=random_state),
                    "params": {"model__n_estimators": [50, 100], "model__learning_rate": [0.01, 0.1], "model__max_depth": [3, 5]}
                },
                {
                    "name": "KNeighborsRegressor",
                    "model": KNeighborsRegressor(),
                    "params": {"model__n_neighbors": [3, 5, 7], "model__weights": ["uniform", "distance"]}
                },
                {
                    "name": "SVR",
                    "model": SVR(),
                    "params": {"model__kernel": ["rbf", "linear"], "model__C": [0.1, 1.0, 10.0]}
                },
            ]

            # Add XGBoost if available
            if HAS_XGBOOST:
                models_config.append({
                    "name": "XGBRegressor",
                    "model": xgb.XGBRegressor(random_state=random_state, verbosity=0),
                    "params": {"model__n_estimators": [50, 100], "model__learning_rate": [0.05, 0.1], "model__max_depth": [3, 5]}
                })

            # Train each model
            for config in models_config:
                try:
                    pipe = Pipeline(steps=[("prep", preprocessor), ("model", config["model"])])
                    
                    if config["params"]:
                        grid = GridSearchCV(pipe, config["params"], cv=cv_folds, n_jobs=-1, scoring="neg_mean_squared_error")
                        grid.fit(X_train, y_train)
                        estimator = grid.best_estimator_
                        best_params = grid.best_params_
                    else:
                        pipe.fit(X_train, y_train)
                        estimator = pipe
                        best_params = {}

                    # Calculate metrics on BOTH train and test sets
                    y_train_pred = estimator.predict(X_train)
                    y_test_pred = estimator.predict(X_test)
                    
                    # Train metrics
                    train_rmse = float(np.sqrt(mean_squared_error(y_train, y_train_pred)))
                    train_r2 = float(r2_score(y_train, y_train_pred))
                    train_mae = float(mean_absolute_error(y_train, y_train_pred))
                    
                    # Test metrics
                    test_rmse = float(np.sqrt(mean_squared_error(y_test, y_test_pred)))
                    test_r2 = float(r2_score(y_test, y_test_pred))
                    test_mae = float(mean_absolute_error(y_test, y_test_pred))
                    
                    # Overfitting detection
                    r2_gap = train_r2 - test_r2
                    rmse_gap_pct = abs(test_rmse - train_rmse) / max(train_rmse, 0.001) * 100
                    
                    # Diagnosis
                    if r2_gap > 0.15:  # Train R2 much better than test R2
                        diagnosis = "overfitting"
                    elif test_r2 < 0.3 and train_r2 < 0.3:  # Both scores poor
                        diagnosis = "underfitting"
                    else:
                        diagnosis = "good_fit"

                    rankings.append({
                        "name": config["name"],
                        "params": best_params,
                        "metrics": {
                            "test": {"rmse": test_rmse, "mae": test_mae, "r2": test_r2},
                            "train": {"rmse": train_rmse, "mae": train_mae, "r2": train_r2},
                            "r2_gap": r2_gap,
                            "rmse_gap_pct": rmse_gap_pct,
                        },
                        "diagnosis": diagnosis,
                        "estimator": estimator,
                    })
                except Exception as e:
                    # Skip models that fail to train
                    print(f"Failed to train {config['name']}: {e}")
                    continue

            # Sort by test R2 (higher is better)
            best = sorted(rankings, key=lambda r: r["metrics"]["test"]["r2"], reverse=True)[0] if rankings else None

        else:  # Classification
            models_config = [
                {
                    "name": "LogisticRegression",
                    "model": LogisticRegression(max_iter=1000),
                    "params": {"model__solver": ["lbfgs", "liblinear"], "model__C": [0.1, 1.0, 10.0]}
                },
                {
                    "name": "DecisionTreeClassifier",
                    "model": DecisionTreeClassifier(random_state=random_state),
                    "params": {"model__max_depth": [5, 10, None], "model__min_samples_split": [2, 5]}
                },
                {
                    "name": "RandomForestClassifier",
                    "model": RandomForestClassifier(random_state=random_state),
                    "params": {"model__n_estimators": [50, 100, 200], "model__max_depth": [10, 20, None]}
                },
                {
                    "name": "GradientBoostingClassifier",
                    "model": GradientBoostingClassifier(random_state=random_state),
                    "params": {"model__n_estimators": [50, 100], "model__learning_rate": [0.01, 0.1], "model__max_depth": [3, 5]}
                },
                {
                    "name": "KNeighborsClassifier",
                    "model": KNeighborsClassifier(),
                    "params": {"model__n_neighbors": [3, 5, 7], "model__weights": ["uniform", "distance"]}
                },
                {
                    "name": "SVC",
                    "model": SVC(probability=True),
                    "params": {"model__kernel": ["rbf", "linear"], "model__C": [0.1, 1.0, 10.0]}
                },
            ]

            # Add XGBoost if available
            if HAS_XGBOOST:
                models_config.append({
                    "name": "XGBClassifier",
                    "model": xgb.XGBClassifier(random_state=random_state, verbosity=0),
                    "params": {"model__n_estimators": [50, 100], "model__learning_rate": [0.05, 0.1], "model__max_depth": [3, 5]}
                })

            # Train each model
            for config in models_config:
                try:
                    pipe = Pipeline(steps=[("prep", preprocessor), ("model", config["model"])])
                    
                    if config["params"]:
                        grid = GridSearchCV(pipe, config["params"], cv=cv_folds, n_jobs=-1, scoring="f1_macro")
                        grid.fit(X_train, y_train)
                        estimator = grid.best_estimator_
                        best_params = grid.best_params_
                    else:
                        pipe.fit(X_train, y_train)
                        estimator = pipe
                        best_params = {}

                    # Calculate metrics on BOTH train and test sets
                    y_train_pred = estimator.predict(X_train)
                    y_test_pred = estimator.predict(X_test)
                    
                    # Train metrics
                    train_acc = float(accuracy_score(y_train, y_train_pred))
                    train_f1 = float(f1_score(y_train, y_train_pred, average="macro"))
                    train_precision = float(precision_score(y_train, y_train_pred, average="macro", zero_division=0))
                    train_recall = float(recall_score(y_train, y_train_pred, average="macro", zero_division=0))
                    
                    # Test metrics
                    test_acc = float(accuracy_score(y_test, y_test_pred))
                    test_f1 = float(f1_score(y_test, y_test_pred, average="macro"))
                    test_precision = float(precision_score(y_test, y_test_pred, average="macro", zero_division=0))
                    test_recall = float(recall_score(y_test, y_test_pred, average="macro", zero_division=0))
                    
                    # Overfitting detection
                    acc_gap = train_acc - test_acc
                    f1_gap = train_f1 - test_f1
                    
                    # Diagnosis
                    if acc_gap > 0.10 or f1_gap > 0.10:  # Train metrics much better than test
                        diagnosis = "overfitting"
                    elif test_acc < 0.50 and train_acc < 0.50:  # Both poor
                        diagnosis = "underfitting"
                    else:
                        diagnosis = "good_fit"

                    rankings.append({
                        "name": config["name"],
                        "params": best_params,
                        "metrics": {
                            "test": {"accuracy": test_acc, "f1_macro": test_f1, "precision": test_precision, "recall": test_recall},
                            "train": {"accuracy": train_acc, "f1_macro": train_f1, "precision": train_precision, "recall": train_recall},
                            "accuracy_gap": acc_gap,
                            "f1_gap": f1_gap,
                        },
                        "diagnosis": diagnosis,
                        "estimator": estimator,
                    })
                except Exception as e:
                    print(f"Failed to train {config['name']}: {e}")
                    continue

            # Sort by test F1 score (higher is better)
            best = sorted(rankings, key=lambda r: r["metrics"]["test"]["f1_macro"], reverse=True)[0] if rankings else None

        if not best:
            raise ValueError("All models failed to train")

        # Extract feature importances
        feature_names: List[str] = []
        try:
            feature_names = list(best["estimator"].named_steps["prep"].get_feature_names_out())
        except Exception:
            feature_names = list(numeric_cols) + list(categorical_cols)

        importances: List[Dict[str, float]] = []
        model = best["estimator"].named_steps["model"]
        try:
            if hasattr(model, "feature_importances_"):
                vals = list(model.feature_importances_)
                for i, nm in enumerate(feature_names[: len(vals)]):
                    importances.append({"feature": nm, "importance": float(vals[i])})
            elif hasattr(model, "coef_"):
                coefs = model.coef_
                arr = coefs[0] if hasattr(coefs, "shape") and len(coefs.shape) > 1 else coefs
                vals = list(np.abs(arr))
                for i, nm in enumerate(feature_names[: len(vals)]):
                    importances.append({"feature": nm, "importance": float(vals[i])})
        except Exception:
            pass

        # Save model artifact
        artifact_id = str(uuid.uuid4())
        artifact_path = os.path.join(self.artifact_dir, f"{artifact_id}.pkl")
        joblib.dump(best["estimator"], artifact_path)
        artifact_url = f"{settings.API_V1_STR}/ml/artifacts/{artifact_id}"

        # Prepare response
        best_public = {"name": best["name"], "params": best["params"], "metrics": best["metrics"]}
        rankings_public = [{"name": r["name"], "params": r["params"], "metrics": r["metrics"]} for r in rankings]
        importances.sort(key=lambda x: x["importance"], reverse=True)

        return {
            "task": task,
            "target": target,
            "best_model": best_public,
            "all_models": rankings_public,
            "feature_importances": importances[:20],  # Top 20 features
            "artifact_id": artifact_id,
            "artifact_url": artifact_url,
            "training_info": {
                "n_models_trained": len(rankings),
                "test_size": test_size,
                "cv_folds": cv_folds,
                "feature_engineering": feature_engineering,
                "has_xgboost": HAS_XGBOOST,
            }
        }