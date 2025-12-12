from typing import Optional, Dict, Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.dataset_service import DatasetService
from app.core.config import settings
import pandas as pd
import numpy as np
import os
import uuid
import base64
from io import BytesIO

try:
    import matplotlib
    matplotlib.use('Agg')  # Non-interactive backend
    import matplotlib.pyplot as plt
    import seaborn as sns
    HAS_MATPLOTLIB = True
except ImportError:
    HAS_MATPLOTLIB = False


class VisualizationService:
    """
    Service for generating EDA visualizations and ML diagnostic plots.
    Returns base64-encoded images that can be embedded in responses.
    """

    def __init__(self, db: AsyncSession):
        self.db = db
        self.dataset_service = DatasetService(db)
        self.viz_dir = os.path.join(settings.UPLOAD_DIR, "visualizations")
        os.makedirs(self.viz_dir, exist_ok=True)

    async def _read_dataset(self, dataset_id: int) -> pd.DataFrame:
        """Read dataset"""
        ds = await self.dataset_service.get_access_checked(dataset_id, None)
        if not ds:
            raise ValueError("Dataset not found or not accessible")
        ver = await self.dataset_service._latest_version(ds)
        if not ver or not ver.file_path:
            raise ValueError("Dataset file not available")
        
        try:
            return pd.read_csv(ver.file_path)
        except Exception as e:
            raise ValueError(f"Failed to read CSV: {e}")

    @staticmethod
    def _fig_to_base64(fig) -> str:
        """Convert matplotlib figure to base64 string"""
        buf = BytesIO()
        fig.savefig(buf, format='png', bbox_inches='tight', dpi=100)
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode('utf-8')
        plt.close(fig)
        return img_base64

    async def generate_distribution_plots(
        self,
        dataset_id: int,
        sample_size: Optional[int] = 10000,
    ) -> Dict[str, Any]:
        """
        Generate histogram/distribution plots for all numeric columns.
        Returns base64-encoded images.
        """
        if not HAS_MATPLOTLIB:
            raise ValueError("Matplotlib not available")

        df = await self._read_dataset(dataset_id)
        
        # Sample if dataset is large
        if len(df) > sample_size:
            df = df.sample(n=sample_size, random_state=42)

        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        
        plots = {}
        
        for col in numeric_cols[:20]:  # Limit to 20 columns
            try:
                fig, ax = plt.subplots(figsize=(8, 5))
                
                # Histogram with KDE
                sns.histplot(df[col].dropna(), kde=True, ax=ax, color='skyblue')
                ax.set_title(f'Distribution of {col}', fontsize=14, fontweight='bold')
                ax.set_xlabel(col)
                ax.set_ylabel('Frequency')
                ax.grid(True, alpha=0.3)
                
                plots[col] = self._fig_to_base64(fig)
            except Exception as e:
                plots[col] = f"Error: {str(e)}"

        return {
            "dataset_id": dataset_id,
            "plot_type": "distribution",
            "num_plots": len(plots),
            "plots": plots,
        }

    async def generate_correlation_heatmap(
        self,
        dataset_id: int,
        sample_size: Optional[int] = 10000,
    ) -> Dict[str, Any]:
        """
        Generate correlation matrix heatmap for numeric columns.
        """
        if not HAS_MATPLOTLIB:
            raise ValueError("Matplotlib not available")

        df = await self._read_dataset(dataset_id)
        
        if len(df) > sample_size:
            df = df.sample(n=sample_size, random_state=42)

        numeric_df = df.select_dtypes(include=[np.number])
        
        if len(numeric_df.columns) < 2:
            raise ValueError("Need at least 2 numeric columns for correlation")

        # Limit to top 30 columns for readability
        if len(numeric_df.columns) > 30:
            # Select columns with highest variance
            variances = numeric_df.var().sort_values(ascending=False)
            top_cols = variances.head(30).index.tolist()
            numeric_df = numeric_df[top_cols]

        corr = numeric_df.corr()

        # Create heatmap
        fig, ax = plt.subplots(figsize=(12, 10))
        sns.heatmap(
            corr,
            annot=True if len(corr) <= 15 else False,  # Only annotate if small
            fmt='.2f',
            cmap='coolwarm',
            center=0,
            square=True,
            linewidths=0.5,
            cbar_kws={"shrink": 0.8},
            ax=ax
        )
        ax.set_title('Correlation Matrix Heatmap', fontsize=16, fontweight='bold', pad=20)
        plt.xticks(rotation=45, ha='right')
        plt.yticks(rotation=0)

        return {
            "dataset_id": dataset_id,
            "plot_type": "correlation_heatmap",
            "num_features": len(corr),
            "plot": self._fig_to_base64(fig),
        }

    async def generate_boxplots(
        self,
        dataset_id: int,
        sample_size: Optional[int] = 10000,
    ) -> Dict[str, Any]:
        """
        Generate boxplots to visualize outliers for numeric columns.
        """
        if not HAS_MATPLOTLIB:
            raise ValueError("Matplotlib not available")

        df = await self._read_dataset(dataset_id)
        
        if len(df) > sample_size:
            df = df.sample(n=sample_size, random_state=42)

        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        
        plots = {}
        
        for col in numeric_cols[:20]:
            try:
                fig, ax = plt.subplots(figsize=(8, 5))
                
                # Boxplot
                sns.boxplot(data=df, y=col, ax=ax, color='lightblue')
                ax.set_title(f'Boxplot of {col} (Outlier Detection)', fontsize=14, fontweight='bold')
                ax.set_ylabel(col)
                ax.grid(True, alpha=0.3, axis='y')
                
                plots[col] = self._fig_to_base64(fig)
            except Exception as e:
                plots[col] = f"Error: {str(e)}"

        return {
            "dataset_id": dataset_id,
            "plot_type": "boxplot",
            "num_plots": len(plots),
            "plots": plots,
        }

    async def generate_scatter_matrix(
        self,
        dataset_id: int,
        columns: Optional[list] = None,
        sample_size: Optional[int] = 5000,
    ) -> Dict[str, Any]:
        """
        Generate scatter plot matrix (pairplot) for selected columns.
        """
        if not HAS_MATPLOTLIB:
            raise ValueError("Matplotlib not available")

        df = await self._read_dataset(dataset_id)
        
        if len(df) > sample_size:
            df = df.sample(n=sample_size, random_state=42)

        if columns:
            df = df[columns]
        else:
            # Auto-select top numeric columns
            numeric_df = df.select_dtypes(include=[np.number])
            if len(numeric_df.columns) > 5:
                # Select columns with highest variance
                variances = numeric_df.var().sort_values(ascending=False)
                df = numeric_df[variances.head(5).index.tolist()]
            else:
                df = numeric_df

        if len(df.columns) < 2:
            raise ValueError("Need at least 2 columns for scatter matrix")

        # Create pairplot
        pairplot = sns.pairplot(df, diag_kind='kde', plot_kws={'alpha': 0.6})
        pairplot.fig.suptitle('Scatter Plot Matrix', y=1.02, fontsize=16, fontweight='bold')

        return {
            "dataset_id": dataset_id,
            "plot_type": "scatter_matrix",
            "num_features": len(df.columns),
            "plot": self._fig_to_base64(pairplot.fig),
        }

    async def generate_learning_curves(
        self,
        train_scores: list,
        test_scores: list,
        train_sizes: Optional[list] = None,
    ) -> Dict[str, Any]:
        """
        Generate learning curves to diagnose overfitting/underfitting.
        
        Args:
            train_scores: List of training scores
            test_scores: List of test scores
            train_sizes: Optional list of training set sizes
        """
        if not HAS_MATPLOTLIB:
            raise ValueError("Matplotlib not available")

        if not train_sizes:
            train_sizes = list(range(1, len(train_scores) + 1))

        fig, ax = plt.subplots(figsize=(10, 6))
        
        ax.plot(train_sizes, train_scores, 'o-', color='blue', label='Training Score', linewidth=2)
        ax.plot(train_sizes, test_scores, 'o-', color='red', label='Test Score', linewidth=2)
        
        ax.fill_between(train_sizes, train_scores, test_scores, alpha=0.1, color='gray')
        
        ax.set_xlabel('Training Examples', fontsize=12)
        ax.set_ylabel('Score', fontsize=12)
        ax.set_title('Learning Curves (Overfitting Diagnosis)', fontsize=14, fontweight='bold')
        ax.legend(loc='best', fontsize=11)
        ax.grid(True, alpha=0.3)
        
        # Add diagnosis
        gap = np.mean(train_scores) - np.mean(test_scores)
        if gap > 0.10:
            diagnosis = "Overfitting detected"
            color = 'red'
        elif np.mean(test_scores) < 0.5:
            diagnosis = "Underfitting detected"
            color = 'orange'
        else:
            diagnosis = "Good fit"
            color = 'green'
        
        ax.text(0.02, 0.98, f'Diagnosis: {diagnosis}', 
                transform=ax.transAxes, fontsize=11, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor=color, alpha=0.3))

        return {
            "plot_type": "learning_curves",
            "diagnosis": diagnosis,
            "train_test_gap": float(gap),
            "plot": self._fig_to_base64(fig),
        }
