#!/bin/bash
# Copyright (C) Mark McIntyre
#

here="$( cd "$(dirname "$0")" >/dev/null 2>&1 ; pwd -P )"
cd $here

echo "install LM-Sensors package if available"
[ "$(which sensors)" == "" ] && sudo apt-get install -y lm-sensors || echo "sensor package available"

if  [ ! -d ~/miniconda3 ] ; then 
    echo "Install miniconda first!" 
    exit
fi 

source ~/miniconda3/etc/profile.d/conda.sh

echo "check the miniconda env"
[ ! -d ~/miniconda3/envs/tackleyinfra ] && conda create -y -n tackleyinfra python=3.14 ||echo "conda env available"

echo "activate and configure the conda env"
conda activate tackleyinfra
pip install -r $here/requirements.txt

echo "install the cron jobs"
python -c "from sendToMQTT import addCrontabs;addCrontabs();"
echo "done"
