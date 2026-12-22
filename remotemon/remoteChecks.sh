#!/bin/bash
# Copyright (C) Mark McIntyre
#

here="$( cd "$(dirname "$0")" >/dev/null 2>&1 ; pwd -P )"
cd $here

source ~/miniconda3/etc/profile.d/conda.sh
conda activate tackleyinfra

python remoteServerStats.py
