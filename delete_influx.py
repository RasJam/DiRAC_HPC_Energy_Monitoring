from influxdb_client import InfluxDBClient
from datetime import datetime

url = "http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

# Create InfluxDB client
client = InfluxDBClient(url=url, token=token, org=org)

# Delete all data
delete_api = client.delete_api()
start = "1970-01-01T00:00:00Z"  # Start time far in the past
stop = datetime.utcnow().isoformat() + "Z"  # Current time as stop time

# Delete all data in the specified bucket
delete_api.delete(start=start, stop=stop, bucket=bucket, org=org, predicate=None)

# Close the client
client.close()

print(f"All data in bucket '{bucket}' has been deleted.")

