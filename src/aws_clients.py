from __future__ import annotations

from functools import lru_cache

import boto3

from .config import settings


@lru_cache(maxsize=1)
def session() -> boto3.Session:
    return boto3.Session(profile_name=settings.profile, region_name=settings.region)


def client(service: str):
    return session().client(service, region_name=settings.region)
