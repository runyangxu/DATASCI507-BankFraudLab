FROM python:3.13-slim

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 demo \
    && install -d -o demo -g demo /home/demo/app
WORKDIR /home/demo/app
ENV PYTHONPATH=/home/demo/app/banking_system:/home/demo/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    DJANGO_SETTINGS_MODULE=config.hosted \
    BANKFRAUD_WORK_DIR=/home/demo/app/bankfraudlab_demo_assets

COPY requirements-hosted.txt .
RUN pip install --no-cache-dir -r requirements-hosted.txt \
    && pip install --no-cache-dir torch==2.9.1+cpu \
       --index-url https://download.pytorch.org/whl/cpu

COPY --chown=demo:demo banking_system banking_system
COPY --chown=demo:demo src src
COPY --chown=demo:demo bankfraudlab_demo_assets.zip .
COPY --chown=demo:demo scripts/start_hosted_demo.sh scripts/
USER demo
RUN python -m zipfile -e bankfraudlab_demo_assets.zip .

EXPOSE 7860
CMD ["sh", "scripts/start_hosted_demo.sh"]
