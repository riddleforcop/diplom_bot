#!/bin/bash
echo app | sudo -S service ssh start
echo app | sudo -S service redis-server start
tail -f /dev/null
