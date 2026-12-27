# Generic Thermostat

**Domoticz Python plugin · Heating · v1.0.0 · 4D**

Control a dedicated On/Off heating switch using one or more temperature sensors. The plugin calculates the average of valid readings, applies separate start and stop thresholds and enforces minimum run and rest times. Device names and status messages are available in English and Romanian.

## Installation

Requires Domoticz with Python plugin support, Python 3.8+ and access to the local Domoticz JSON API. Uses only the Python standard library. No pip packages or dzVents scripts are required.

Run as the Domoticz service user. Adjust the installation path and service name if needed.

```bash
cd ~/domoticz/plugins
git clone https://github.com/blooesky/domoticz-generic-thermostat.git
sudo systemctl restart domoticz
```

For manual installation, extract the repository into a single folder under the Domoticz plugins directory. Place plugin.py directly in that folder.

In **Setup → Hardware**, add **Generic Thermostat**. Allow new devices while the plugin creates its controls. Use one instance per zone and a separate switch per instance. This release creates new devices and uses the hardware key GenericThermostat.

## Configuration

| Hardware field | Example | Purpose |
| --- | --- | --- |
| Temperature Sensor IDX | 101,102 | Comma-separated device IDs with a numeric Temp reading in °C |
| Heating Switch IDX | 103 | Dedicated On/Off switch. On must request heat |
| Setpoint IDX | 0 | 0 creates an internal setpoint. A positive IDX selects an external setpoint |
| Cold Tolerance | 0.3 | Degrees below target to start heating |
| Hot Tolerance | 0.2 | Degrees above target to stop heating |
| Minimum ON Time | 5 | Minimum run time in minutes |
| Minimum OFF Time | 5 | Minimum rest time in minutes |
| Sensor Timeout | 30 | Maximum reading age in minutes |
| Domoticz API Port | 8080 | Local HTTP port or a trusted HTTPS URL such as https://localhost:8443 |
| Language | English | English or Română |

**Entering the port enables live commands.** Verify the switch IDX before saving. Even when the thermostat switch is off, the plugin can turn off its assigned relay. Disable any other controller using that relay. For a dry run, assign a virtual On/Off switch.

The API must be reachable over loopback. If Basic authentication is required, copy api.example.json to api.json in the plugin directory, restrict access to the service user, set username and password and restart Domoticz. These credentials are shared by instances in that folder. The hardware port overrides the file URL and simulation setting. Keep api.json private.

## Operation

At a target of 23 °C with the example tolerances, heating starts at or below 22.7 °C and stops at or above 23.2 °C. Between these thresholds the relay keeps its state. A restart with the relay off starts a new minimum rest interval. Zero disables the corresponding timer.

| Device | Function |
| --- | --- |
| Thermostat ON/OFF | Enable regulation or request shutdown |
| Thermostat Setpoint | Internal target, 5–35 °C, initially 23 °C |
| Average Temperature | Mean of valid sensor readings |
| Thermostat Status | Heating, Idle, timer waits or errors |
| Valid temp sensors | Valid readings out of configured sensors, e.g. 1/2. N/A indicates incomplete API data |

Choose a timeout longer than the normal sensor reporting interval. Zero disables the age check. Domoticz HaveTimeout still applies. If all readings are invalid or the setpoint is invalid, the plugin requests shutdown. Manual Off bypasses the minimum run time.

API failures or stopping Domoticz can leave a relay on. Keep independent heating protections in place and verify shutdown before maintenance. Relay status reflects the state reported by Domoticz.

## Maintenance

For a cloned installation, run `git pull --ff-only` in the plugin folder and restart Domoticz. Run `python3 test_vt.py` for local tests using a simulated API.
