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

# Function to query the power data from InfluxDB
def query_power_data(start_time, end_time, nodes):
    headers = {
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache'
    }

    # Ensure fresh connection
    with InfluxDBClient(url=url, token=token, org=org, headers=headers) as client:
        query_api = client.query_api()

        # Convert datetime objects to UTC strings in the required format
        start_time_utc = start_time.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        end_time_utc = end_time.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

        # Print time range for debugging
        print(f"Querying from {start_time_utc} to {end_time_utc} in UTC")

        power_data = {}

        # InfluxDB Flux query for each node to get the power data (filtering by specific fields)
        for node in nodes:
            query = f'''
            from(bucket: "{bucket}") 
            |> range(start: {start_time_utc}, stop: {end_time_utc})
            |> filter(fn: (r) => r._measurement == "node_data")
            |> filter(fn: (r) => r._field == "average")
            |> filter(fn: (r) => r.node == "{node}")
            '''
            print(f"Running query for {node}: {query}")
            result = query_api.query(query=query)

            # Check if there is any result
            if not result or all(len(table.records) == 0 for table in result):
                print(f"No data found for {node} in the specified time range.")
                power_data[node] = None
            else:
                # Extract the power data for the node
                node_data = []
                for table in result:
                    for record in table.records:
                        time_stamp = record.get_time()
                        value = record.get_value()
                        field = record.get_field()

                        # Convert UTC timestamp to local time
                        time_stamp_local = time_stamp.astimezone(pytz.timezone("Europe/London"))
                        node_data.append((time_stamp_local, field, value))
                        print(f"Node: {node}, Time: {time_stamp_local}, Field: {field}, Value: {value}")

                power_data[node] = node_data
        
        return power_data
    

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

if __name__ == "__main__":
    # Get user input for start time, end time, and node numbers
    start_time_str = input("Enter the start time (YYYY-MM-DDTHH:MM:SS) in local time: ")
    end_time_str = input("Enter the end time (YYYY-MM-DDTHH:MM:SS) in local time: ")
    nodes = input("Enter the node numbers (comma-separated): ").split(",")

    # Define local timezone (London)
    local_tz = pytz.timezone("Europe/London")

    # Convert start and end times to datetime objects with local timezone
    start_time = local_tz.localize(datetime.strptime(start_time_str, "%Y-%m-%dT%H:%M:%S"))
    end_time = local_tz.localize(datetime.strptime(end_time_str, "%Y-%m-%dT%H:%M:%S"))

    # Convert node strings to integers and format them correctly
    nodes = [f"dnode{int(node.strip()):03d}" for node in nodes]

    # Query the power data for each node
    power_data = query_power_data(start_time, end_time, nodes)
    print(start_time, end_time)

    print(f"\nPower data for each node between {start_time_str} and {end_time_str}:")
    for node, data in power_data.items():
        if data:
            print(f"{node}: {len(data)} data points")
        else:
            print(f"{node}: No data available")
    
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