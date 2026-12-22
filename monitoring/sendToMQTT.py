#
# Python script to publish diskspace and cputemp data to MQTT
# Copyright (C) Mark McIntyre
#
#

from paho.mqtt.publish import multiple
import os
import sys
import platform 
import logging
import logging.handlers
from crontab import CronTab
import configparser
import datetime
import shutil
import ssl
import subprocess

try:
    from psutil import boot_time
    boottime = True
except:
    boottime = False

log = logging.getLogger("sendtomqtt")
log.setLevel(logging.INFO)


def getBootTime():
    if boottime:
        last_reboot = boot_time()
        return datetime.datetime.fromtimestamp(last_reboot).strftime('%Y-%m-%dT%H:%M:%SZ')
    else:
        log.warning('boot time not available')
        return 'unavailable'


def addCrontabs():
    local_path =os.path.dirname(os.path.abspath(__file__))
    cron = CronTab(user=True)
    for job in cron:
        if 'logToMQTT' in job.command:
            cron.remove(job)
            cron.write()
    job = cron.new(f'{local_path}/logToMQTT.sh >> /dev/null 2>&1')
    job.setall('*/5', '*', '*', '*', '*')
    cron.write()
    return 


def getTlsConfig(localcfg):
    mqport = int(localcfg['mqtt']['mqport'])
    cafile = localcfg['mqtt'].get('cafile', '')
    if cafile:
        tls = {'ca_certs':cafile, 'cert_reqs':ssl.CERT_NONE, 'tls_version':ssl.PROTOCOL_TLS}
    elif mqport == 8883:
        tls = {'ca_certs':None, 'cert_reqs':ssl.CERT_NONE, 'tls_version':ssl.PROTOCOL_TLS}
    else:
        tls = None
    return tls


def clientId(base):
    # MQTT client IDs must be unique per broker. Include the hostname so
    # several RMS hosts sharing one broker don't disconnect each other.
    return f'{base}-{platform.node()}'


def getCpuTemp():
    if sys.platform != 'win32':
        if os.path.isfile('/sys/class/thermal/thermal_zone0/temp'):
            cputemp = float(open('/sys/class/thermal/thermal_zone0/temp', 'r').readline().strip())/1000
        else:
            data = subprocess.check_output(['sensors', '-u']).decode('utf-8')
            data = data.split('\n')
            coretemps = [x for x in data if 'temp' in x and 'crit' not in x and ':' in x]
            ctmax = 0
            for ct in coretemps:
                keyval = ct.split(':')
                if len(keyval) > 1 and keyval[1] !='':
                    thist = float(keyval[1])
                    ctmax = max(thist, ctmax)
            cputemp = ctmax
    else:
        log.warning('cputemp not supported on windows')
        cputemp=0
    return cputemp


def sendToMqtt(localcfg):
    broker = localcfg['mqtt']['broker']
    mqport = int(localcfg['mqtt']['mqport'])
    auth = {'username': localcfg['mqtt']['username'], 'password': localcfg['mqtt']['password']}
    tls = getTlsConfig(localcfg)
    clientid = clientId('serverstatus')

    hname = platform.uname().node

    usage = shutil.disk_usage('.')
    # this shows how much space is unavailable. (not the same as 'used')
    diskspace = round((1 - usage.free/usage.total)*100, 2)
    cputemp = getCpuTemp()
    lastboot = getBootTime()

    topicroot = 'servers'
    msgs = [(f'{topicroot}/{hname}/cputemp', cputemp, 1, True),
            (f'{topicroot}/{hname}/diskspace', diskspace,1, True),
            (f'{topicroot}/{hname}/lastboot', lastboot,1, True)]
    log.info(msgs)    
    ret = multiple(msgs=msgs, hostname=broker, port=mqport, client_id=clientid, keepalive=60, auth=auth, tls=tls)

    return ret


def setupLogging(logdir, logprefix):
    reporttime = datetime.datetime.now(tz=datetime.timezone.utc)
    logfilename = os.path.join(logdir, f'{logprefix}.log')
    handler = logging.handlers.TimedRotatingFileHandler(logfilename, when='D', interval=1) 
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter(fmt='%(asctime)s-%(levelname)s-%(module)s-line:%(lineno)d - %(message)s', 
        datefmt='%Y/%m/%d %H:%M:%S')
    handler.setFormatter(formatter)
    log.addHandler(handler)

    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    formatter = logging.Formatter(fmt='%(asctime)s-%(levelname)s-%(module)s-line:%(lineno)d - %(message)s', 
        datefmt='%Y/%m/%d %H:%M:%S')
    ch.setFormatter(formatter)
    log.addHandler(ch)
    return 


if __name__ == '__main__':
    srcdir = os.path.split(os.path.abspath(__file__))[0]
    localcfg = configparser.ConfigParser()
    localcfg.read(os.path.join(srcdir, 'config.ini'))
    logdir = os.path.expanduser(localcfg['site']['logdir'])
    os.makedirs(logdir, exist_ok=True)

    setupLogging(logdir,'sendtomqtt')

    sendToMqtt(localcfg)
