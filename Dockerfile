FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# App dependencies + pytest live only inside the image.
# Nothing is installed on the host machine.
COPY requirements.txt requirements-dev.txt ./
RUN python -m pip install --upgrade pip \
    && pip install -r requirements-dev.txt

# AWS CLI v2 from the official installer. Do NOT use `pip install awscli`:
# that is CLI v1, which has no `aws configure sso` / `aws sso login`
# commands used in the setup guide.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl unzip less groff-base \
    && arch="$(dpkg --print-architecture)" \
    && case "$arch" in \
         amd64) aws_arch="x86_64" ;; \
         arm64) aws_arch="aarch64" ;; \
         *) echo "Unsupported architecture: $arch" >&2; exit 1 ;; \
       esac \
    && curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-${aws_arch}.zip" -o /tmp/awscliv2.zip \
    && unzip -q /tmp/awscliv2.zip -d /tmp \
    && /tmp/aws/install \
    && rm -rf /tmp/aws /tmp/awscliv2.zip /var/lib/apt/lists/* \
    && aws --version

COPY . .

# Default: show CLI help. Real commands are passed via docker compose run.
CMD ["python", "-m", "src.main", "--help"]
