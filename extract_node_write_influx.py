import time
import redfish
from datetime import datetime, timedelta
from influxdb_client import InfluxDBClient, WriteOptions, Point

# Configuration for Redfish and InfluxDB
base_url_pattern = "dnode{:03d}.mgmt.local"
username = "REDACTED"
password = "REDACTED"
url = "http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

w_options = WriteOptions(batch_size=1,  # Writing each point separately
                         flush_interval=1_000,
                         jitter_interval=1_000,
                         retry_interval=5_000,
                         max_retries=5,
                         max_retry_delay=30_000,
                         max_close_wait=300_000,
                         exponential_base=2)

# Function to process a single node and return the data
def process_node(node_number):
    base_url = base_url_pattern.format(node_number)
    print(f"Processing node: {base_url}")
    try:
        REST_OBJ = redfish.RedfishClient(base_url=base_url, username=username, password=password)
        REST_OBJ.login(auth="session")
        response = REST_OBJ.get('/redfish/v1/chassis/1/power/fastpowermeter')
        REST_OBJ.logout()
        
        if response.status == 200:
            return {
                "node": node_number,
                "data": response.dict
            }
        else:
            print(f"Error: Non-200 response for node {node_number}")
            return None
    except Exception as e:
        print(f"Error processing node {node_number}: {e}")
        return None

# Function to extract required fields and format them as JSON
def extract_required_fields(node_data, last_EndTime):
    extracted_data = []
    StartTime = None
    EndTime = None
    
    if node_data:
        power_details = node_data['data'].get('PowerDetail', [])
        now = datetime.utcnow()
        twenty_minutes_ago = now - timedelta(minutes=20)
        
        if power_details:
            StartTime = datetime.strptime(power_details[0].get('Time'), "%Y-%m-%dT%H:%M:%SZ")
            EndTime = datetime.strptime(power_details[-1].get('Time'), "%Y-%m-%dT%H:%M:%SZ")
        
        for entry in power_details:
            timestamp_str = entry.get('Time')
            if timestamp_str:
                timestamp = datetime.strptime(timestamp_str, "%Y-%m-%dT%H:%M:%SZ")
                if last_EndTime is not None and timestamp <= last_EndTime:
                    # Skip data before the overlap time
                    continue
                if twenty_minutes_ago <= timestamp <= now:
                    extracted_data.append({
                        "measurement": "node_data",
                        "tags": {
                            "node": "dnode{:03d}".format(int(node_data.get("node")))
                        },
                        "time": timestamp_str,
                        "fields": {
                            "average": entry.get('Average'),
                            "minimum": entry.get('Minimum'),
                            "maximum": entry.get('Peak')
                        }
                    })
    return extracted_data, StartTime, EndTime

'''The above function, prevents overlapping. it chekcs if the timestamp of the entry is less than the last entry of the last 20 minutes cycle and if yes it skips that entry until
this does not happend and starts adding the power data to the list.'''

# Function to write data to InfluxDB
def write_to_influxdb(data):
    with InfluxDBClient(url=url, token=token, org=org) as client:
        write_api = client.write_api(write_options=w_options)
        for entry in data:
            point = Point(entry["measurement"]) \
                .tag("node", entry["tags"]["node"]) \
                .field("average", entry["fields"]["average"]) \
                .field("minimum", entry["fields"]["minimum"]) \
                .field("maximum", entry["fields"]["maximum"]) \
                .time(entry["time"])
            write_api.write(bucket=bucket, record=point)
        print(f"All data from the last 20 minutes was written to InfluxDB.")

# Main processing loop
if __name__ == "__main__":
    start_node_number = 1
    last_EndTime = [None] * (201 - start_node_number)  # Initialize the last_EndTime variable to track the last timestamp. This list include the timestamp of the last entry of all nodes of each cycle

    total_processing_delay = 0  # Variable to store the total processing delay in the first cycle
    first_cycle = True  # Flag to identify the first cycle

    while True:
        # Adjust start time based on the total delay from the first cycle for subsequent cycles
        if not first_cycle:
            print(f"Sleeping for {total_processing_delay} seconds before starting next cycle.")
            time.sleep(max(0, total_processing_delay))  # Sleep based on the processing time calculated in the first cycle

        start_time = time.time()  # Start time of the current cycle
        all_extracted_data = []  # Initialize list to collect all node data

        for node_number in range(start_node_number, 201):  # Adjust range as necessary
            node_start_time = time.time()  # Capture the start time for processing the node

            # Process the node and extract data
            node_data = process_node(node_number)
            extracted_data, StartTime, EndTime = extract_required_fields(node_data, last_EndTime[node_number - 1])

            if extracted_data:
                # Update the last_EndTime for the node
                last_EndTime[node_number - 1] = EndTime
                all_extracted_data.extend(extracted_data)  # Collect all non-overlapping data
                print(f"Node {node_number:03d}: Extracted {len(extracted_data)} entries")

        # Calculate the total processing delay for the first cycle
        if first_cycle:
            total_processing_delay = time.time() - start_time  # Total time taken to process all nodes
            print(f"Total processing delay in first cycle: {total_processing_delay} seconds")
            first_cycle = False  # First cycle completed

        # Write all collected data to InfluxDB at once
        if all_extracted_data:
            write_to_influxdb(all_extracted_data)

        elapsed_time = time.time() - start_time
        # Sleep until the next 20-minute interval, accounting for delays
        time_to_sleep = max(0, 1200 - elapsed_time - 180)  # max prevents the time to be negative. (1200 seconds = 20 minutes). 180 is a random amount of time to prevent gaps
        if time_to_sleep > 0:
            print(f"Sleeping for {time_to_sleep} seconds until the next 20-minute interval.")
            time.sleep(time_to_sleep)
