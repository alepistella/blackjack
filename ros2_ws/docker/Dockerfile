# SPDX-FileCopyrightText: 2026 Alessandro Pistella
# SPDX-License-Identifier: Apache-2.0
#
# Image of the Blackjack ROS 2 system (BJ-SRS-DEP-001 to DEP-005).
#
# Base: the official ROS 2 Jazzy image for arm64, named by digest so that a
# build of next year starts from the same bytes as the build of today.
# Nothing is installed on the board: everything the system needs is here.
#
# Targets
#   runtime   the system, run as a user that is not root
#   test      runtime plus the tools of the quality gate; used to run the tests
#
# Build, from ros2_ws:  docker build -f docker/Dockerfile --target runtime -t blackjack/ros:0.1.0 .

ARG ROS_IMAGE=ros:jazzy-ros-base@sha256:5147d3ae250ce754afd399f6bfec15b33dd4e473ca357e30432a3182031bfad6

FROM ${ROS_IMAGE} AS build

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
      python3-msgpack \
      python3-pip \
      ros-jazzy-diagnostic-msgs \
      ros-jazzy-imu-filter-madgwick \
      ros-jazzy-robot-localization \
      ros-jazzy-robot-state-publisher \
      ros-jazzy-rosbridge-server \
      ros-jazzy-tf2-ros \
      ros-jazzy-xacro \
    && rm -rf /var/lib/apt/lists/*

# Client of the router of the board (MPL-2.0), the version used on the bench.
# It is pure Python and needs msgpack only, installed above from the distribution.
RUN pip3 install --no-cache-dir --no-deps --break-system-packages arduino-router-bridge==0.5.1

WORKDIR /ws
COPY src src
RUN . /opt/ros/jazzy/setup.sh && colcon build --merge-install --install-base /opt/blackjack \
      --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
    && rm -rf build log \
    && chmod -R a+rX /opt/blackjack

# ---------------------------------------------------------------- runtime
FROM build AS runtime

# A user that is not root (BJ-SRS-DEP-003). The group of the router socket is
# given at run time (compose: group_add), because its number belongs to the board.
RUN useradd --create-home --uid 10021 --shell /usr/sbin/nologin blackjack
COPY docker/entrypoint.sh /entrypoint.sh
# The mode of a copied file is the one it has on the build host: set it here.
RUN chmod 0755 /entrypoint.sh
USER blackjack
ENV ROS_DOMAIN_ID=21 \
    RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
    ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET \
    ROS_LOG_DIR=/tmp/ros_log \
    HOME=/tmp \
    PYTHONUNBUFFERED=1
ENTRYPOINT ["/entrypoint.sh"]
# The executable itself, not `ros2 run`: the stop signal of the container must
# reach the process, which then sends zero speed and gives the link back.
CMD ["/opt/blackjack/lib/blackjack_base/hardware"]

# ---------------------------------------------------------------- test
FROM build AS test

RUN apt-get update && apt-get install -y --no-install-recommends \
      python3-flake8 \
      python3-mypy \
      python3-pytest \
      python3-pytest-cov \
      ros-jazzy-launch-testing-ros \
    && rm -rf /var/lib/apt/lists/*
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 0755 /entrypoint.sh
ENV ROS_DOMAIN_ID=99 \
    RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
    ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
    ROS_LOG_DIR=/tmp/ros_log \
    PYTHONUNBUFFERED=1
ENTRYPOINT ["/entrypoint.sh"]
CMD ["python3", "-m", "pytest", "-q", "-p", "no:cacheprovider", "/ws/src/blackjack_base/test"]
