ARG UPSTREAM_WORKER_IMAGE=nf-boptest/worker:0.9.0-9b1610b
FROM ${UPSTREAM_WORKER_IMAGE} AS upstream

FROM nf-sdk-single-zone/runtime:source
ARG UPSTREAM_WORKER_IMAGE
ARG UPSTREAM_WORKER_IMAGE_ID=unverified
COPY --from=upstream /worker /worker
COPY --from=upstream /Spawn-light-0.4.3-7048a72798-Linux /Spawn-light-0.4.3-7048a72798-Linux
RUN ln -sf /boptest/version.txt /version.txt
COPY models/ /audit/models/
COPY licenses/EnergyPlus-LICENSE.txt /audit/licenses/EnergyPlus-LICENSE.txt
COPY worker/cleanup_compat.py /tmp/cleanup-patch-test/cleanup_compat.py
COPY worker/test_cleanup_compat.py /tmp/cleanup-patch-test/test_cleanup_compat.py
RUN PYTHONPATH=/tmp/cleanup-patch-test /miniconda/envs/pyfmi3/bin/python -m unittest discover -s /tmp/cleanup-patch-test -p test_cleanup_compat.py -v
COPY worker/cleanup_compat.py /worker/jobs/boptest_run_test/cleanup_compat.py
COPY worker/apply_worker_cleanup_patch.py /tmp/apply_worker_cleanup_patch.py
ENV NF_BOPTEST_UPSTREAM_WORKER_IMAGE=${UPSTREAM_WORKER_IMAGE}
ENV NF_BOPTEST_UPSTREAM_WORKER_IMAGE_ID=${UPSTREAM_WORKER_IMAGE_ID}
RUN /miniconda/envs/pyfmi3/bin/python /tmp/apply_worker_cleanup_patch.py
COPY worker/test_job_cleanup_integration.py /tmp/test_job_cleanup_integration.py
RUN PYTHONPATH=/tmp /miniconda/envs/pyfmi3/bin/python -m unittest -v test_job_cleanup_integration
ENV HOME=/home/boptest
ENV SPAWN_VERSION=light-0.4.3-7048a72798
ENV PATH=/miniconda/envs/pyfmi3/bin:/Spawn-light-0.4.3-7048a72798-Linux/bin:${PATH}
ENV PYTHONPATH=/worker:/worker/jobs:/boptest:/boptest/lib:/boptest/lib/kpis:/boptest/lib/forecast:/boptest/lib/data
WORKDIR /
LABEL org.nf.boptest.upstream.version="0.9.0" \
      org.nf.boptest.upstream.commit="9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9" \
      org.nf.boptest.cleanup-patch="nf-boptest-worker-cleanup-before-archive/2"
CMD ["-m", "worker"]
