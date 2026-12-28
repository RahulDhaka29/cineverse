FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
WORKDIR /srv/cv
COPY requirements.txt .
RUN python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt && useradd -m -u 1000 runner
COPY --chown=1000:1000 . /srv/cv/
USER runner
EXPOSE 7860
CMD ["gunicorn","--config","gunicorn_conf.py","--workers","1","--threads","3","--timeout","160","--graceful-timeout","30","--keep-alive","5","--error-logfile","-","cloud_entry:app"]
