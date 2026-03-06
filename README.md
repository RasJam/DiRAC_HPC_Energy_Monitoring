# DiRAC-Energy-Monitoring
Monitoring energy for jobs on DiRAC


This repository contains a cleaned public version of a project developed during my internship with the STFC DiRAC HPC facility.

Infrastructure credentials and sensitive configuration have been removed.


The explenation of the codes (main ones):
 
extract_node_write_influx.py : 
keeps extracting data from the nodes and write them to influxDB every 20 minutes.
 
process_influx.py : 
based on the input start time and end time and node numbers, it calculates the total energy used by the nodes, plots power vs time and sends them by email. 
 
job_process.py:
Based on the input job ID, calculates the total energy the job used, plot power vs time and emails them. (If there are missing data in the time range of the job, it will calculate the energy only based on the data which exist, so it is important to run the extract_node_write_influx.py long enough before using this code to avoid wrong energy value. Also, If the job is not completed, the energy will be calculated until now.)
 
monthly_process_influx.py : 
gives monthly report of combined cluster energy usage and power vs time graphs every month.
 
 
Other ones:
 
delete_influx.py : 
clears the whole influxDB
 
check_influx.py and testinflux.py : 
these are both for querying a single node which were used as example
