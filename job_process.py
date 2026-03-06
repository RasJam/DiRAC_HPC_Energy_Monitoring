from influxdb_client import InfluxDBClient
from datetime import datetime
import pytz
import matplotlib.pyplot as plt
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import os
import subprocess #getting job ID

# Configuration for InfluxDB
url = "http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

# Email Configuration (from your screenshot)
smtp_host = "localhost"
smtp_port = 25
sender_email = "REDACTED"
receiver_email = "REDACTED"  # Change this to the actual recipient's email

# Function to query the power data from InfluxDB and track missing data
def query_power_data(start_time, end_time, nodes, interval_minutes=1):
    headers = {
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache'
    }

    with InfluxDBClient(url=url, token=token, org=org, headers=headers) as client:
        query_api = client.query_api()

        start_time_utc = start_time.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        end_time_utc = end_time.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

        power_data = {}
        missing_data_count = {}  # Dictionary to store missing data count for each node

        # Calculate the total number of expected data points
        total_duration = (end_time - start_time).total_seconds() / 60  # total minutes in the range
        expected_data_points = int(total_duration / interval_minutes)

        for node in nodes:
            query = f'''
            from(bucket: "{bucket}") 
            |> range(start: {start_time_utc}, stop: {end_time_utc})
            |> filter(fn: (r) => r._measurement == "node_data")
            |> filter(fn: (r) => r._field == "average")
            |> filter(fn: (r) => r.node == "{node}")
            '''

            result = query_api.query(query=query)

            if not result or all(len(table.records) == 0 for table in result):
                print(f"No data found for {node} in the specified time range.")
                power_data[node] = None
                # Mark all expected data points as missing
                missing_data_count[node] = expected_data_points  
            else:
                node_data = []
                missing_data_count[node] = expected_data_points  # Start with all points as missing

                # Loop through results and record valid data points
                for table in result:
                    for record in table.records:
                        time_stamp = record.get_time()
                        value = record.get_value()

                        if value is not None:
                            # Convert UTC timestamp to local time and record valid data
                            time_stamp_local = time_stamp.astimezone(pytz.timezone("Europe/London"))
                            node_data.append((time_stamp_local, record.get_field(), value))
                            missing_data_count[node] -= 1  # Decrease missing count for each valid data point

                power_data[node] = node_data

        return power_data, missing_data_count

    

def calculate_energy(power_data, start_time, end_time):
    total_time = (end_time - start_time).total_seconds() / 3600.0  # Convert to hours
    
    all_values = []
    for node, data in power_data.items():
        if data:
            # Extract only the power values (ignore the timestamps)
            values = [value for _, _, value in data]  # Adjusted for the additional field data
            all_values.extend(values)
    
    if len(all_values) == 0:
        return 0  # Handle the case where there is no data
    
    average_power = sum(all_values) / len(all_values)  # Calculate the average power
    
    total_energy = average_power * total_time  # Calculate the total energy (in watt-hours)
    
    return total_energy

def plot_power_vs_time_for_each_node(power_data):
    plot_filenames = []
    
    for node, data in power_data.items():
        if data:
            plt.figure(figsize=(10, 6))
            times = [time_stamp for time_stamp, _, _ in data]
            power_values = [value for _, _, value in data]
            
            plt.plot(times, power_values, label=f"Node: {node}")
            plt.xlabel("Time")
            plt.ylabel("Power (Watts)")
            plt.title(f"Power vs. Time for {node}")
            plt.legend()
            plt.grid(True)
            plt.xticks(rotation=45)
            plt.tight_layout()

            # Save the plot to a file with node number in the filename
            plot_filename = f"power_vs_time_{node}.png"
            plt.savefig(plot_filename)
            plt.close()
            
            plot_filenames.append(plot_filename)
    
    return plot_filenames

def send_email_with_attachments(energy_value, plot_filenames):
    # Email content
    subject = "Energy Consumption Report"
    body = f"The total energy consumed is {energy_value} Wh. Please find the attached power vs. time graphs."

    # Create a multipart message
    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = receiver_email
    msg['Subject'] = subject

    # Attach the body of the email
    msg.attach(MIMEText(body, 'plain'))

    # Attach each plot file to the email
    for plot_filename in plot_filenames:
        with open(plot_filename, "rb") as attachment:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(attachment.read())
            encoders.encode_base64(part)
            part.add_header(
                "Content-Disposition",
                f"attachment; filename= {plot_filename}",
            )
            msg.attach(part)

    # Send the email
    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.send_message(msg)
        print(f"Email sent to {receiver_email} with energy value and graphs attached.")

    # Remove the plot files after sending
    for plot_filename in plot_filenames:
        os.remove(plot_filename)


def get_job_info(job_id):
    try:
        # Run the sacct command to get the job information
        command = [
            'sacct',
            '-j', job_id,
            '--format=JobID,User,Account,AllocCPUS,State,Start,End,NodeList',
            '-P'  # Pipe delimiter
        ]
        result = subprocess.run(command, stdout=subprocess.PIPE, text=True)

        # Check if the job ID was found
        if result.returncode != 0 or not result.stdout.strip():
            print(f"Job ID {job_id} not found.")
            return None

        # Parse the output
        output_lines = result.stdout.strip().split('\n')

        if len(output_lines) < 3:
            print(f"Job ID {job_id} information not found.")
            return None

        # Extract the header and the actual job information
        headers = output_lines[0].split('|')
        job_info_line = output_lines[1].split('|')

        # Create a dictionary from the header and job data
        job_info = dict(zip(headers, job_info_line))

        # Get the NodeList field
        nodes = job_info.get('NodeList')

        return {
            'Job ID': job_info.get('JobID'),
            'User': job_info.get('User'),
            'Account': job_info.get('Account'),
            'Allocated CPUs': job_info.get('AllocCPUS'),
            'State': job_info.get('State'),
            'Start Time': job_info.get('Start'),
            'End Time': job_info.get('End'),
            'Nodes': nodes
        }

    except Exception as e:
        print(f"An error occurred in processing job: {e}")
        return None


if __name__ == "__main__":

    # Define local timezone (London)
    local_tz = pytz.timezone("Europe/London")

    job_id = input("Enter the job_ID: ")
    
    # Extract start time, end time, and node list from job info
    job_info = get_job_info(job_id)
    start_time_str = job_info.get('Start Time')
    end_time_str = job_info.get('End Time')
    nodes = job_info.get('Nodes')

    if start_time_str == "Unknown":
        print("Error in extracting the start time of the job.")
    elif end_time_str == "Unknown":
        print("The job is not completed yet. The energy is calculated until now.")
        start_time = local_tz.localize(datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S"))
        end_time = local_tz.localize(datetime.now().replace(microsecond=0))
        end_time_str = end_time.strftime('%Y-%m-%dT%H:%M:%S')
    else:
        start_time = local_tz.localize(datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S"))
        end_time = local_tz.localize(datetime.strptime(end_time_str, "%Y-%m-%dT%H:%M:%S")) 

    nodes = nodes.replace("dnode[", "").replace("]", "")
    if not nodes:
        raise ValueError("No nodes found for the specified job ID.")

    list_nodes = []
    ranges = nodes.split(',')
    
    for part in ranges:
        if '-' in part:
            start, end = part.split('-')
            list_nodes.extend(range(int(start), int(end) + 1))
        else:
            if part.strip().isdigit():
                list_nodes.append(int(part.strip()))
            else:
                print(f"Skipping invalid node value: {part}")

    formatted_nodes = [f"dnode{int(node_number):03d}" for node_number in list_nodes]

    # Query the power data for all nodes and get missing data count
    power_data, missing_data_count = query_power_data(start_time, end_time, formatted_nodes)

    # Display power data information and missing data points
    total_missing_data_points = 0  # Variable to track total missing data points
    print(f"\nPower data for each node between {start_time_str} and {end_time_str}:")
    for node, data in power_data.items():
        if data:
            print(f"{node}: {len(data)} data points, {missing_data_count[node]} missing data points")
        else:
            print(f"{node}: No data available, {missing_data_count[node]} missing data points")
        
        # Accumulate the total number of missing data points
        total_missing_data_points += missing_data_count[node]

    # Display total missing data points
    print(f"\nTotal missing data points across all nodes: {total_missing_data_points}")

    # Calculate total energy consumed
    total_energy = calculate_energy(power_data, start_time, end_time)
    print(f"\nTotal energy consumed (in watt-hours): {total_energy} Wh")

    # Plot power vs time for each node and get the filenames of the saved plots
    plot_filenames = plot_power_vs_time_for_each_node(power_data)

    # Send the email with the energy value and the plots attached
    send_email_with_attachments(total_energy, plot_filenames)


'''
we will give the start time and end time in local time to the code. the code should convert it to UTC 
and get the appropriate data from the influxDB according to this UTC time range. 
now after getting the data and we want to print them out, all the timestamps printed 
out should again be converted to local timezone so when we look at it don't get confused. 
'''
