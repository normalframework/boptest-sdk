FROM lbnlblum/ubuntu-1804_jmodelica_trunk@sha256:b7195e58a521636f2f56e1999fe6f0cdca64127fd3c2f575c6a0f6432b4778a9
USER root
RUN python -m pip install --no-cache-dir pandas==0.24.2 python-dateutil==2.8.2 pytz==2021.3 six==1.16.0
COPY ibpsa.tar.gz /tmp/ibpsa.tar.gz
RUN mkdir -p /opt/modelica-ibpsa && tar -xzf /tmp/ibpsa.tar.gz -C /opt/modelica-ibpsa --strip-components=1 && rm /tmp/ibpsa.tar.gz
COPY upstream/parsing /opt/boptest/parsing
COPY upstream/data /opt/boptest/data
ENV JMODELICA_HOME=/usr/local/JModelica \
    IPOPT_HOME=/usr/local/Ipopt-3.12.4 \
    SUNDIALS_HOME=/usr/local/JModelica/ThirdParty/Sundials \
    SEPARATE_PROCESS_JVM=/usr/lib/jvm/java-8-openjdk-amd64/ \
    JAVA_HOME=/usr/lib/jvm/java-8-openjdk-amd64/ \
    PYTHONPATH=/usr/local/JModelica/Python:/usr/local/JModelica/Python/pymodelica:/opt/boptest \
    MODELICAPATH=/opt/modelica-ibpsa:/usr/local/JModelica/ThirdParty/MSL
USER developer
WORKDIR /audit
ENTRYPOINT ["python"]
