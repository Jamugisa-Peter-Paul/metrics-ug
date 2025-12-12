from prometheus_client import Counter, Histogram

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

DATASET_DOWNLOADS = Counter(
    "dataset_downloads_total",
    "Dataset download count",
    ["dataset_id"],
)

def observe_request(method: str, path: str, status: int, duration: float) -> None:
    REQUEST_COUNT.labels(method=method, path=path, status=str(status)).inc()
    REQUEST_LATENCY.labels(method=method, path=path).observe(duration)

def inc_dataset_download(dataset_id: int) -> None:
    DATASET_DOWNLOADS.labels(dataset_id=str(dataset_id)).inc()