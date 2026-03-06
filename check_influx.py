from influxdb_client import InfluxDBClient

url = "http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

# Create InfluxDB client
client = InfluxDBClient(url=url, token=token, org=org)

# Query the data
query_api = client.query_api()
query = f'from(bucket: "{bucket}") |> range(start: -48h)'  # Adjust the range as needed
result = query_api.query(org=org, query=query)

# Print the result
for table in result:
    for record in table.records:
        print(record)

# Close the client
client.close()
