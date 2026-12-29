FROM eclipse-temurin:25-jdk-noble@sha256:4b8048a40721206a8880e8cd3a6a699fb3d94be4afb5c8ff587bbd8b303149a1
ARG ARCHIVE=ghidra_12.2_PUBLIC_20261016.zip
ARG SHA256=2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl unzip procps tar file binutils \
    libfontconfig1 libfreetype6 libglib2.0-0t64 libx11-6 libxi6 libxrender1 libxtst6 \
    && rm -rf /var/lib/apt/lists/*
RUN curl -fL --retry 3 "https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/$ARCHIVE" -o /tmp/g.zip \
    && echo "$SHA256  /tmp/g.zip" | sha256sum -c - \
    && unzip -q /tmp/g.zip -d /opt && rm /tmp/g.zip
ENV GHIDRA_INSTALL_DIR=/opt/ghidra_12.2_PUBLIC REA_ANALYSIS_PROVIDER=ghidra
