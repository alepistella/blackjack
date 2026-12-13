# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Toolchain of the base firmware: arduino-cli, ESP32 core, libraries and
# esptool, each at a pinned version (versions.yml, libraries.txt).
# Built by ansible/setup.yml; not meant to be built by hand.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}
ARG TARGETARCH
ARG ARDUINO_CLI_VERSION
ARG ARDUINO_CLI_SHA256_ARM64
ARG ARDUINO_CLI_SHA256_AMD64
ARG ESP32_CORE_VERSION
ARG ESPTOOL_VERSION
ENV DEBIAN_FRONTEND=noninteractive \
    ARDUINO_DIRECTORIES_DATA=/opt/arduino/data \
    ARDUINO_DIRECTORIES_USER=/opt/arduino/user \
    ARDUINO_DIRECTORIES_DOWNLOADS=/opt/arduino/downloads \
    ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS=https://espressif.github.io/arduino-esp32/package_esp32_index.json \
    ARDUINO_UPDATER_ENABLE_NOTIFICATION=false
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl python3 python3-venv python-is-python3 \
    && rm -rf /var/lib/apt/lists/*
RUN set -eux; \
    case "${TARGETARCH}" in \
        arm64) name=Linux_ARM64; sum="${ARDUINO_CLI_SHA256_ARM64}" ;; \
        amd64) name=Linux_64bit; sum="${ARDUINO_CLI_SHA256_AMD64}" ;; \
        *) echo "unsupported architecture: ${TARGETARCH}"; exit 1 ;; \
    esac; \
    curl -fsSL -o /tmp/cli.tgz "https://github.com/arduino/arduino-cli/releases/download/v${ARDUINO_CLI_VERSION}/arduino-cli_${ARDUINO_CLI_VERSION}_${name}.tar.gz"; \
    echo "${sum}  /tmp/cli.tgz" | sha256sum -c -; \
    tar -xzf /tmp/cli.tgz -C /usr/local/bin arduino-cli; \
    rm /tmp/cli.tgz
RUN arduino-cli core update-index \
    && arduino-cli core install "esp32:esp32@${ESP32_CORE_VERSION}" \
    && rm -rf /opt/arduino/downloads/*
COPY libraries.txt /opt/toolchain/libraries.txt
RUN set -eux; \
    arduino-cli lib update-index; \
    while IFS= read -r lib; do \
        [ -z "${lib}" ] || arduino-cli lib install --no-deps "${lib}"; \
    done < /opt/toolchain/libraries.txt; \
    rm -rf /opt/arduino/downloads/*
# esptool for reading and writing the flash: a released version of its own,
# not the development build that this core carries for its uploads.
RUN python3 -m venv /opt/esptool \
    && /opt/esptool/bin/pip install --no-cache-dir "esptool==${ESPTOOL_VERSION}" \
    && ln -s /opt/esptool/bin/esptool /usr/local/bin/esptool
COPY selfcheck.sh /usr/local/bin/toolchain-selfcheck
RUN chmod 755 /usr/local/bin/toolchain-selfcheck
