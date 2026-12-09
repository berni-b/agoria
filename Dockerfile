FROM quay.io/jupyter/base-notebook:latest

USER root

RUN apt-get update --yes && \
    apt-get install --yes --no-install-recommends git && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

USER ${NB_UID}

RUN pip install --no-cache-dir matplotlib numpy sympy

# Copy source and install agoria
COPY --chown=${NB_UID}:${NB_GID} . /tmp/agoria
RUN pip install --no-cache-dir /tmp/agoria && \
    rm -rf /tmp/agoria

# Content repo mount point
RUN mkdir -p /home/jovyan/study

ENV STUDY_DIR=/home/jovyan/study
ENV AGORIA_JUPYTER="jupyter lab"

# Start JupyterLab with no token (local dev tool)
CMD ["start-notebook.py", \
     "--ServerApp.token=''", \
     "--ServerApp.password=''", \
     "--ServerApp.open_browser=False"]
