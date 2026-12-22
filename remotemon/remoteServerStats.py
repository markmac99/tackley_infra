#!/bin/bash

# copyright Mark McIntyre, 2023-

import datetime
import os
import sys
import paramiko
from paho.mqtt.publish import multiple
import configparser
import datetime
import ssl
import platform
import logging
import logging.handlers

log = logging.getLogger("remotemon")
log.setLevel(logging.INFO)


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
    # several hosts sharing one broker don't disconnect each other.
    return f'{base}-{platform.node()}'


def getDF(hn):
    dfpct = 0
    config=paramiko.config.SSHConfig.from_path(os.path.expanduser('~/.ssh/config'))
    sitecfg = config.lookup(hn)
    if 'user' not in sitecfg.keys():
        log.warning(f'unable to connect to {hn} - no entry in ssh config file')
        return False
    ssh_client = paramiko.SSHClient()
    ssh_client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    pkey = paramiko.RSAKey.from_private_key_file(sitecfg['identityfile'][0])
    # print(sitecfg)
    try:
        ssh_client.connect(sitecfg['hostname'], username=sitecfg['user'], pkey=pkey, look_for_keys=False, timeout=10)
        stdin, stdout, stderr = ssh_client.exec_command('df .')
        res = stdout.readlines()
        sizedata = res[1].split()
        tot = float(sizedata[1])
        used = float(sizedata[2])
        log.info(f'{tot}, {used}, {used/tot*100.0}')
        dfpct = used/tot
    except Exception as e:
        log.warning(f'connection to {sitecfg["hostname"]} failed')
        print(e)
        dfpct = False
    ssh_client.close()
    return dfpct


def sendDataToMQTT(localcfg):
    broker = localcfg['mqtt']['broker']
    mqport = int(localcfg['mqtt']['mqport'])
    auth = {'username': localcfg['mqtt']['username'], 'password': localcfg['mqtt']['password']}
    tls = getTlsConfig(localcfg)
    clientid = clientId('remoteservers')

    hosts = localcfg['remotehosts']['hostlist'].split(',')
    msgs = []
    for hn in hosts:
        dfpct = getDF(hn)
        msgs.append((f'servers/{hn}/pctused', round(dfpct*100,2), 1, True))
    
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

    setupLogging(logdir, 'remotemon')

    sendDataToMQTT(localcfg)
