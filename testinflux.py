#!/bin/env python3
import time
from influxdb_client import InfluxDBClient, Point, WriteOptions
from influxdb_client.client.write_api import SYNCHRONOUS

# This has all changed a lot since influxDB 1, documentation
# is fairly thorough though: https://influxdb-client.readthedocs.io/en/stable/usage.html


url="http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

w_options = WriteOptions(batch_size=500,
                         flush_interval=2_000,
                         jitter_interval=1_000,
                         retry_interval=5_000,
                         max_retries=5,
                         max_retry_delay=30_000,
                         max_close_wait=300_000,
                         exponential_base=2)

tstamp = int(1e9*time.time())

with InfluxDBClient( url=url, org=org, token=token ) as _client:
    with _client.write_api( write_options=w_options ) as _write_client:
        _write_client.write( bucket, org, "measurement1,tag1=1.5 value=150 %i\nmeasurement1,tag1=2.5 value=150 %i" % (tstamp,tstamp) )

    _query = _client.query_api()
    query = 'from(bucket:"%s")\
            |> range(start: -48h)\
            |> filter(fn:(r) => r._measurement == "measurement1")' % (bucket,)
    result = _query.query(org=org,query=query)
    print(result.to_json(indent=2))

