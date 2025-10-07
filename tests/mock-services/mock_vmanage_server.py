"""
Mock vManage server for testing.
Simulates basic vManage API endpoints for authentication and data retrieval.
"""
from flask import Flask, request, jsonify, make_response
import ssl

app = Flask(__name__)

# Mock data storage
sessions = {}
devices = [
    {
        'system-ip': '10.0.0.1',
        'host-name': 'test-device-1',
        'device-type': 'vedge',
        'reachability': 'reachable'
    },
    {
        'system-ip': '10.0.0.2',
        'host-name': 'test-device-2',
        'device-type': 'vedge',
        'reachability': 'reachable'
    }
]


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return 'OK', 200


@app.route('/j_security_check', methods=['POST'])
def login():
    """Mock login endpoint."""
    username = request.form.get('j_username')
    password = request.form.get('j_password')

    if username == 'testuser' and password == 'testpass':
        session_id = 'mock-session-12345'
        sessions[session_id] = True
        response = make_response('', 200)
        response.headers['Set-Cookie'] = f'JSESSIONID={session_id}; Path=/'
        return response
    else:
        return 'Unauthorized', 401


@app.route('/dataservice/client/token', methods=['GET'])
def get_token():
    """Mock token endpoint."""
    cookie = request.headers.get('Cookie', '')
    if 'mock-session' in cookie:
        return 'mock-token-xyz', 200
    return 'Unauthorized', 401


@app.route('/dataservice/device', methods=['GET'])
def get_devices():
    """Mock device list endpoint."""
    token = request.headers.get('X-XSRF-TOKEN')
    if token == 'mock-token-xyz':
        return jsonify({'data': devices}), 200
    return jsonify({'error': {'details': 'Unauthorized'}}), 401


@app.route('/dataservice/device/system/info', methods=['GET'])
def get_system_info():
    """Mock system info endpoint."""
    device_id = request.args.get('deviceId')
    token = request.headers.get('X-XSRF-TOKEN')

    if token != 'mock-token-xyz':
        return jsonify({'error': {'details': 'Unauthorized'}}), 401

    # Find device
    device = next((d for d in devices if d['system-ip'] == device_id), None)
    if device:
        return jsonify({
            'data': [{
                'host-name': device['host-name'],
                'system-ip': device['system-ip'],
                'device-type': device['device-type'],
                'uptime': '1 day, 2:30:45',
                'version': '20.9.2'
            }]
        }), 200

    return jsonify({'error': {'details': 'Device not found'}}), 404


@app.route('/dataservice/device/interface', methods=['GET'])
def get_interfaces():
    """Mock interface endpoint."""
    device_id = request.args.get('deviceId')
    token = request.headers.get('X-XSRF-TOKEN')

    if token != 'mock-token-xyz':
        return jsonify({'error': {'details': 'Unauthorized'}}), 401

    return jsonify({
        'data': [
            {
                'ifname': 'GigabitEthernet0/0/0',
                'vdevice-host-name': 'test-device-1',
                'description': 'WAN Interface',
                'rx-kbps': 1500,
                'tx-kbps': 1200,
                'rx-errors': 0,
                'tx-errors': 0,
                'rx-drops': 0,
                'tx-drops': 0
            }
        ]
    }), 200


@app.route('/logout', methods=['GET'])
def logout():
    """Mock logout endpoint."""
    response = make_response('', 302)
    response.headers['Location'] = 'https://mock-vmanage/welcome.html?nocache='
    return response


if __name__ == '__main__':
    # Create self-signed certificate context
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_default_certs()

    # Run without SSL verification for testing
    app.run(host='0.0.0.0', port=8443, debug=True, ssl_context='adhoc')
