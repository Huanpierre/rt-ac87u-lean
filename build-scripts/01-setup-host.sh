#!/bin/bash
# Prepare an Ubuntu 22.04 build host for Asuswrt-Merlin 384.13_x (RT-AC87U).
# Run as root on a VM or WSL2 distro kept for this: it changes the host system-wide
# (gcc/cc become GCC 9, and 02-build.sh makes /bin/sh bash and python Python 2).
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

dpkg --add-architecture i386
apt-get update -q
apt-get install -y -q \
  autoconf automake autopoint bash bison bzip2 build-essential cmake cpio diffutils \
  dos2unix file flex g++ g++-multilib gawk gcc-multilib gettext git gperf groff-base \
  gtk-doc-tools intltool lib32ncurses-dev lib32stdc++6 lib32z1-dev libelf-dev:i386 \
  libelf1:i386 libexpat1-dev libglib2.0-dev libltdl-dev liblzo2-dev libncurses5 \
  libncurses5-dev libproxy-dev libslang2 libssl-dev libtool libtool-bin libvorbis-dev \
  libxml-parser-perl libxml2-dev m4 make mtd-utils patch perl pkg-config python2 \
  python3 sed shtool squashfs-tools subversion tar texinfo unzip uuid-dev wget \
  xsltproc xutils-dev zlib1g zlib1g-dev ccache \
  qemu-system-arm qemu-user-static binfmt-support xz-utils lzma rsync curl jq \
  dnsmasq-base socat bind9-dnsutils isc-dhcp-client iproute2 openssh-client
# (the last line is for the emulator: the simulated ISP, console access and the test PCs)

# Host compiler: GCC 11 (Ubuntu 22.04 default) defaults to -fno-common, which breaks
# the 2020-era host tools in the Merlin tree. Use GCC 9 as the host gcc/g++.
apt-get install -y -q gcc-9 g++-9 gcc-9-multilib g++-9-multilib
for t in gcc cc; do ln -sf /usr/bin/gcc-9 /usr/local/bin/$t; done
for t in g++ c++; do ln -sf /usr/bin/g++-9 /usr/local/bin/$t; done
ln -sf /usr/bin/cpp-9 /usr/local/bin/cpp

mkdir -p /build
cd /build

# Toolchains (hndtools-arm-linux-2.6.36-uclibc-4.5.3 for the ARM Northstar platform), at the
# commit the releases were built with
TOOLCHAIN_COMMIT=534d20bd56e90838e4aeeacfcd9cb80199545ac1
if [ ! -d am-toolchains ]; then
  git init -q am-toolchains
  git -C am-toolchains remote add origin https://github.com/RMerl/am-toolchains.git
  git -C am-toolchains fetch -q --depth 1 origin $TOOLCHAIN_COMMIT
  git -C am-toolchains checkout -q FETCH_HEAD
fi
ln -sfn /build/am-toolchains/brcm-arm-sdk/hndtools-arm-linux-2.6.36-uclibc-4.5.3 /opt/brcm-arm
ln -sfn /build/am-toolchains/brcm-mips-sdk/tools/brcm /opt/brcm
# The 2012 cross-compiler needs its own bundled 32-bit gmp/mpfr/mpc libraries
echo /opt/brcm-arm/lib > /etc/ld.so.conf.d/brcm-arm.conf
ldconfig
# The source tree tracks release/src-rt-6.x.4708/toolchains as a symlink to Merlin's own
# /home/merlin/am-toolchains/brcm-arm-sdk; provide that path rather than editing the tree.
mkdir -p /home/merlin && ln -sfn /build/am-toolchains /home/merlin/am-toolchains

# Merlin source: the RT-AC87U release tag, plus 386.14_2 (RT-AC68U, same platform) for backports
if [ ! -d merlin ]; then
  git clone --depth 1 --branch 384.13_10 https://github.com/RMerl/asuswrt-merlin.ng.git merlin
fi
if [ ! -d merlin-386 ]; then
  git clone --depth 1 --branch 386.14_2 https://github.com/RMerl/asuswrt-merlin.ng.git merlin-386
fi

echo "SETUP-DONE"
