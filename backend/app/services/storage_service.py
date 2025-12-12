import boto3
from app.core.config import settings

class StorageService:
    def __init__(self):
        self.s3 = boto3.client("s3", region_name=settings.AWS_REGION, aws_access_key_id=settings.AWS_ACCESS_KEY_ID, aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY)

    def presign_upload(self, key: str, expires: int = 3600):
        return self.s3.generate_presigned_url("put_object", Params={"Bucket": settings.AWS_S3_BUCKET, "Key": key}, ExpiresIn=expires)

    def presign_download(self, key: str, expires: int = 3600):
        return self.s3.generate_presigned_url("get_object", Params={"Bucket": settings.AWS_S3_BUCKET, "Key": key}, ExpiresIn=expires)