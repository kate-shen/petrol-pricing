#!/bin/sh

# From https://jackwhitworth.com/blog/dockerise-python-with-a-background-cron-runner/

# Set container ENV vars to be accessible by CRON
printenv > /etc/environment

# Create CRON's log file so it's immediately available
touch /var/log/cron.log

# Start CRON runner in the background
cron &

# Tail the cron log file with a prefix, in the background
tail -f /var/log/cron.log &

# Start Streamlit
exec streamlit run app.py --server.port=8501 --server.address=0.0.0.0