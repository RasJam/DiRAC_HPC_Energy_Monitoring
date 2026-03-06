#!/usr/bin/env python3
#!/usr/bin/env python3
import time
from datetime import datetime, timedelta
from influxdb_client import InfluxDBClient
import pytz
import matplotlib.pyplot as plt
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders

# Configuration for InfluxDB
url = "http://dmonitor.eth.local:8086"
token = "REDACTED"
org = "UoL"
bucket = "powermon/autogen"

# SMTP Configuration
smtp_host = "localhost"
smtp_port = 25
sender_email = "REDACTED"
recipient_email = "REDACTED"  # Replace with the actual recipient email

# Function to query the power data from InfluxDB
def query_power_data_for_day(day_start, day_end, nodes):
    headers = {
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache'
    }

    with InfluxDBClient(url=url, token=token, org=org, headers=headers) as client:
        query_api = client.query_api()

        # Convert datetime objects to UTC strings in the required format
        day_start_utc = day_start.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        day_end_utc = day_end.astimezone(pytz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

        power_data = []

        for node in nodes:
            query = f'''
            from(bucket: "{bucket}") 
            |> range(start: {day_start_utc}, stop: {day_end_utc})
            |> filter(fn: (r) => r._measurement == "node_data")
            |> filter(fn: (r) => r._field == "average")
            |> filter(fn: (r) => r.node == "{node}")
            '''
            result = query_api.query(query=query)

            for table in result:
                for record in table.records:
                    value = record.get_value()
                    power_data.append(value)
        
        return power_data

# Function to calculate daily energy consumption
def calculate_daily_energy(start_date, end_date, nodes):
    current_date = start_date
    daily_energy_usage = []

    while current_date <= end_date:
        day_start = current_date.replace(hour=0, minute=0, second=0)
        day_end = day_start + timedelta(days=1)

        power_data = query_power_data_for_day(day_start, day_end, nodes)

        if power_data:
            average_power = sum(power_data) / len(power_data)
            daily_energy = average_power * 24  # Energy for the whole day in watt-hours
            daily_energy_usage.append((current_date, daily_energy))
        else:
            daily_energy_usage.append((current_date, 0))

        current_date += timedelta(days=1)
    
    return daily_energy_usage

# Function to plot the daily energy usage vs time graph
def plot_daily_energy_usage(daily_energy_usage, month_year):
    dates = [day for day, _ in daily_energy_usage]
    energies = [energy for _, energy in daily_energy_usage]

    plt.figure(figsize=(12, 6))
    plt.plot(dates, energies, marker='o')
    plt.xlabel("Date")
    plt.ylabel("Daily Energy Usage (Wh)")
    plt.title(f"Daily Energy Usage vs. Time for {month_year}")
    plt.grid(True)
    plt.xticks(rotation=45)
    plt.tight_layout()

    # Save the plot
    plot_filename = f"daily_energy_usage_{month_year}.png"
    plt.savefig(plot_filename)
    plt.close()

    return plot_filename

# Function to send the email with the graph attached
def send_email_with_attachment(subject, body, attachment_filename):
    msg = MIMEMultipart()
    msg['From'] = sender_email
    msg['To'] = recipient_email
    msg['Subject'] = subject

    # Attach the body with the msg instance
    msg.attach(MIMEText(body, 'plain'))

    # Open the file to be sent
    attachment = open(attachment_filename, "rb")

    # Instance of MIMEBase and named as p
    part = MIMEBase('application', 'octet-stream')

    # To change the payload into encoded form
    part.set_payload((attachment).read())

    # Encode into base64
    encoders.encode_base64(part)

    part.add_header('Content-Disposition', f"attachment; filename= {attachment_filename}")

    # Attach the instance 'part' to instance 'msg'
    msg.attach(part)

    # Create SMTP session for sending the mail
    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.send_message(msg)

    print(f"Email sent to {recipient_email} with attachment {attachment_filename}")

# Main processing loop
if __name__ == "__main__":
    # Define local timezone (London)
    local_tz = pytz.timezone("Europe/London")
    
    # Define the node numbers automatically for all 200 nodes
    nodes = [f"dnode{node_number:03d}" for node_number in range(1, 201)]

    while True:
        # Get current date and determine start and end dates for the month
        now = datetime.now(local_tz)
        start_date = now.replace(day=1, hour=0, minute=0, second=0)
        next_month = start_date.replace(day=28) + timedelta(days=4)
        end_date = next_month - timedelta(days=next_month.day)
        month_year = now.strftime("%B_%Y")

        print(f"Generating monthly report for {month_year}...")

        # Calculate daily energy usage for the month
        daily_energy_usage = calculate_daily_energy(start_date, end_date, nodes)

        # Plot the daily energy usage and get the plot filename
        plot_filename = plot_daily_energy_usage(daily_energy_usage, month_year)

        # Send the email with the plot attached
        email_subject = f"Monthly Energy Usage Report - {month_year}"
        email_body = f"Please find attached the energy usage report for {month_year}."
        send_email_with_attachment(email_subject, email_body, plot_filename)

        # Calculate the time until the start of the next month
        next_month_start = end_date + timedelta(days=1)
        sleep_time = (next_month_start - datetime.now(local_tz)).total_seconds()

        print(f"Sleeping for {sleep_time} seconds until the next month's report generation.")
        time.sleep(sleep_time)
