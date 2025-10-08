import json
import requests
import urllib3
import logging
from influxdb_client import InfluxDBClient, Point, WritePrecision
from influxdb_client.client.write_api import SYNCHRONOUS
from typing import List
from dotenv import load_dotenv
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Load environment variables from .env file
# In Docker container, .env is in /app; in local dev, it's in project root
dotenv_path = os.path.join(os.getcwd(), '.env')
if not os.path.exists(dotenv_path):
    # Fallback to looking in parent directories for local development
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    dotenv_path = os.path.join(root_dir, '.env')
load_dotenv(dotenv_path)

# SSL Verification Configuration
# WARNING: Disabling SSL verification is insecure and should only be used
# with self-signed certificates in controlled environments
VERIFY_SSL = os.getenv('ACI_VERIFY_SSL', 'false').lower() == 'true'

if not VERIFY_SSL:
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    logger.warning(
        "SSL certificate verification is DISABLED for ACI. "
        "This is insecure and should only be used with self-signed certificates. "
        "Set ACI_VERIFY_SSL=true in .env to enable verification."
    )

# Get APIC credentials from environment variables
apic_url = os.getenv('ACI_APIC_URL', '').replace('https://', '').replace('http://', '')
apic_username = os.getenv('ACI_APIC_USERNAME', '')
apic_password = os.getenv('ACI_APIC_PASSWORD', '')

if not apic_url or not apic_username or not apic_password:
    logger.error("Missing ACI APIC credentials. Set ACI_APIC_URL, ACI_APIC_USERNAME, and ACI_APIC_PASSWORD in .env")
    raise ValueError("Missing ACI APIC credentials")

# Get the correct influxdb environment variables
influxdb_url = os.getenv("INFLUXDB_URL")
influxdb_token = os.getenv("INFLUXDB_INIT_ADMIN_TOKEN")
influxdb_org = os.getenv("INFLUXDB_INIT_ORG")
influxdb_bucket = os.getenv("INFLUXDB_INIT_BUCKET")

def setup_influxdb_client(url, token, org, bucket):
    client = InfluxDBClient(url=url, token=token, org=org)
    return client

influxdb_client = setup_influxdb_client(url=influxdb_url, token=influxdb_token, org=influxdb_org, bucket=influxdb_bucket)

def apic_login(apic: str, username: str, password: str) -> dict:
    """ APIC login and return session cookie """
    apic_cookie = {}
    credentials = {'aaaUser': {'attributes': {'name': username, 'pwd': password }}}
    json_credentials = json.dumps(credentials)
    base_url = 'https://' + apic + '/api/aaaLogin.json'

    try:
        login_response = requests.post(base_url, data=json_credentials, verify=VERIFY_SSL, timeout=10)
        login_response.raise_for_status()

        login_response_json = login_response.json()
        token = login_response_json['imdata'][0]['aaaLogin']['attributes']['token']
        apic_cookie['APIC-Cookie'] = token
        logger.info(f"Successfully authenticated to ACI APIC at {apic}")
        return apic_cookie
    except requests.exceptions.RequestException as e:
        logger.error(f"Failed to authenticate to ACI APIC at {apic}: {e}")
        raise
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        logger.error(f"Failed to parse ACI APIC login response from {apic}: {e}")
        logger.debug(f"Response text: {login_response.text if 'login_response' in locals() else 'N/A'}")
        raise

def apic_logout(apic: str, cookie:dict) -> dict:
    """ APIC logout and return response """
    base_url = 'https://' + apic + '/api/aaaLogout.json'

    post_response = requests.post(base_url, cookies=cookie, verify=VERIFY_SSL, timeout=10)

    return post_response

def apic_query(apic: str, path: str, cookie: dict) -> dict:
    """ APIC 'GET' query and return response """
    base_url = 'https://' + apic + path

    get_response = requests.get(base_url, cookies=cookie, verify=VERIFY_SSL, timeout=10)

    return get_response

def aci_system_health(apic: str, cookie: dict) -> dict:
    path = '/api/class/fabricHealthTotal.json'
    response = apic_query(apic, path, cookie)
    response_json = json.loads(response.text)

    system_health = {
        'fabricHealthTotal_attributes_dn': response_json['imdata'][0]['fabricHealthTotal']['attributes']['dn'],
        'fabricHealthTotal_attributes_cur': int(response_json['imdata'][0]['fabricHealthTotal']['attributes']['cur']),
        'apic_url': apic
    }

    return system_health

def aci_tenant_health(apic: str, cookie: dict) -> list:
    path = '/api/class/fvTenant.json?rsp-subtree-include=health'
    response = apic_query(apic, path, cookie)
    response_json = json.loads(response.text)

    tenant_health_list = []

    for tenant in response_json['imdata']:
        tenant_tags = {
            'fvTenant_attributes_name': tenant['fvTenant']['attributes']['name'],
            'apic_url': apic
        }
        tenant_fields = {
            'fvTenant_children_0_healthInst_attributes_cur': int(tenant['fvTenant']['children'][0]['healthInst']['attributes']['cur'])
        }
        tenant_health_list.append((tenant_tags, tenant_fields))

    return tenant_health_list

def aci_node_health(apic: str, cookie: dict) -> list:
    path = '/api/class/topSystem.json?rsp-subtree-include=health'
    response = apic_query(apic, path, cookie)
    response_json = json.loads(response.text)

    node_health_list = []

    for node_info in response_json['imdata']:
        if 'children' not in node_info['topSystem']:
            continue

        node_tags = {
            'topSystem_attributes_name': node_info['topSystem']['attributes']['name'],
            'topSystem_attributes_oobMgmtAddr': node_info['topSystem']['attributes']['oobMgmtAddr'],
            'topSystem_attributes_podId': node_info['topSystem']['attributes']['podId'],
            'topSystem_attributes_role': node_info['topSystem']['attributes']['role'],
            'apic_url': apic
        }

        node_fields = {
            'topSystem_children_0_healthInst_attributes_cur': int(node_info['topSystem']['children'][0]['healthInst']['attributes']['cur']),
            'topSystem_attributes_systemUpTime': node_info['topSystem']['attributes']['systemUpTime'],
            'topSystem_attributes_state': node_info['topSystem']['attributes']['state']
        }

        node_health_list.append((node_tags, node_fields))

    return node_health_list

def aci_faults(apic: str, cookie: dict) -> dict:
    path = '/api/class/faultCountsWithDetails.json'
    response = apic_query(apic, path, cookie)
    response_json = json.loads(response.text)

    faults_tags = {
        'apic_url': apic
    }
    
    faults_fields = {
        'faultCountsWithDetails_attributes_crit': response_json['imdata'][0]['faultCountsWithDetails']['attributes']['crit'],
        'faultCountsWithDetails_attributes_maj': response_json['imdata'][0]['faultCountsWithDetails']['attributes']['maj'],
        'faultCountsWithDetails_attributes_minor': response_json['imdata'][0]['faultCountsWithDetails']['attributes']['minor'],
        'faultCountsWithDetails_attributes_warn': response_json['imdata'][0]['faultCountsWithDetails']['attributes']['warn']
    }

    return (faults_tags, faults_fields)

def aci_apic(apic: str, cookie: dict) -> list:
    path = '/api/class/infraWiNode.json'
    response = apic_query(apic, path, cookie)
    response_json = json.loads(response.text)

    apic_data_list = []
    unique_apic_names = set()

    for apic_info in response_json['imdata']:
        node_name = apic_info['infraWiNode']['attributes']['nodeName']

        if node_name not in unique_apic_names:
            unique_apic_names.add(node_name)
            
            apic_tags = {
                'infraWiNode_attributes_nodeName': node_name,
                'infraWiNode_attributes_addr': apic_info['infraWiNode']['attributes']['addr'],
                'apic_url': apic
            }
            
            apic_fields = {
                'infraWiNode_attributes_health': apic_info['infraWiNode']['attributes']['health'],
                'infraWiNode_attributes_apicMode': apic_info['infraWiNode']['attributes']['apicMode'],
                'infraWiNode_attributes_adminSt': apic_info['infraWiNode']['attributes']['adminSt'],
                'infraWiNode_attributes_operSt': apic_info['infraWiNode']['attributes']['operSt'],
                'infraWiNode_attributes_failoverStatus': apic_info['infraWiNode']['attributes']['failoverStatus']
            }
            
            apic_data_list.append((apic_tags, apic_fields))

    return apic_data_list

def json_to_influxdb(json_data, measurement, tags=None):
    point = Point(measurement)
    for key, value in json_data.items():
        point.field(key, value)
    if tags:
        for key, value in tags.items():
            point.tag(key, value)
    return point

def write_to_influxdb(client, data_points, org, bucket):
    write_api = client.write_api(write_options=SYNCHRONOUS)
    write_api.write(bucket, org, data_points)

# Initialize the APIC connection
apic_cookie = apic_login(apic=apic_url, username=apic_username, password=apic_password)

# ACI System Health
system_health = aci_system_health(apic=apic_url, cookie=apic_cookie)
influx_system_health = json_to_influxdb(system_health, "aci_system_health", tags={"apic_url": apic_url})
write_to_influxdb(influxdb_client, [influx_system_health], influxdb_org, influxdb_bucket)

# ACI Tenant Health
tenant_health_list = aci_tenant_health(apic=apic_url, cookie=apic_cookie)
influx_tenant_health_list = [json_to_influxdb(fields, "aci_tenant_health", tags=tags) for tags, fields in tenant_health_list]
write_to_influxdb(influxdb_client, influx_tenant_health_list, influxdb_org, influxdb_bucket)

# ACI Node Health
node_health_list = aci_node_health(apic=apic_url, cookie=apic_cookie)
influx_node_health_list = [json_to_influxdb(fields, "aci_node_health", tags=tags) for tags, fields in node_health_list]
write_to_influxdb(influxdb_client, influx_node_health_list, influxdb_org, influxdb_bucket)

# ACI Faults
faults_tags, faults_fields = aci_faults(apic=apic_url, cookie=apic_cookie)
influx_faults = json_to_influxdb(faults_fields, "aci_faults", tags=faults_tags)
write_to_influxdb(influxdb_client, [influx_faults], influxdb_org, influxdb_bucket)

# ACI APIC
apic_data_list = aci_apic(apic=apic_url, cookie=apic_cookie)
influx_apic_data_list = [json_to_influxdb(fields, "aci_apic", tags=tags) for tags, fields in apic_data_list]
write_to_influxdb(influxdb_client, influx_apic_data_list, influxdb_org, influxdb_bucket)

# Close the APIC connection
logout_response = apic_logout(apic=apic_url, cookie=apic_cookie)