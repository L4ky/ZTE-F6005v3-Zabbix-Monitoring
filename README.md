# Zabbix Monitoring for ZTE F6005v3

This integration monitors a **ZTE F6005v3 GPON ONT** with Zabbix. The plugin authenticates to the ONT's local web interface, collects the status data exposed by its firmware, and returns it as JSON. Zabbix Agent exposes three `UserParameter` keys, which the server-side template can use to collect and display the individual metrics.

It provides visibility into device health, GPON registration and optical status, and LAN-port status without exposing the ONT management interface to the Internet.

## Components

| Path | Contents |
| --- | --- |
| [`agent-plugin/main.py`](agent-plugin/main.py) | Python script that connects to the ONT and returns JSON data. |
| [`agent-plugin/f6005v3-monitor.conf`](agent-plugin/f6005v3-monitor.conf) | The three Zabbix Agent `UserParameter` definitions. |
| [`template/zbx_export_templates.yaml`](template/zbx_export_templates.yaml) | Zabbix 6.4 template (`F6005-Exporter`) to import and link to the monitored host. |

## How it works

Each execution opens an HTTP session to the ONT, retrieves its login tokens, authenticates, and requests the selected status page.

| Zabbix key | Command | Returned data |
| --- | --- | --- |
| `f6005-info-raw` | `main.py --info` | Device information, CPU and memory usage, uptime, and other system values exposed by the firmware. |
| `f6005-pon-raw` | `main.py --pon` | LOS and GPON registration status, CATV information, PON uptime, and optical parameters. |
| `f6005-lan-raw` | `main.py --lan` | Status and parameters for the LAN ports reported by the ONT. |

The output is a JSON object. Property names depend on the ONT firmware, so the template must extract the fields actually returned by the device, normally with dependent items and JSONPath preprocessing.

## Requirements

- A Linux host running Zabbix Agent or Zabbix Agent 2, with IP connectivity to the ONT.
- Python 3 with the `requests` and `xmltodict` modules.
- Valid credentials for the ONT web interface.
- HTTP access to the ONT web UI.
- A Zabbix >= 6.4 server where the template can be imported and linked.

## Agent installation

The following example uses `/etc/zabbix` for the script and `/etc/zabbix/zabbix_agentd.d` for agent include files. Adjust paths to your Linux distribution and to your Zabbix Agent 2 configuration, if applicable.


1. Edit `agent-plugin/f6005v3-monitor.conf`: replace `ONT_IP`, `USERNAME`, and `PASSWORD` in all three lines. The configuration contains credentials, so do not commit the edited file.

2. Copy the script and the agent configuration file:

   ```bash
   sudo install -m 0750 agent-plugin/main.py /etc/zabbix/main.py
   sudo install -o root -g zabbix -m 0640 agent-plugin/f6005v3-monitor.conf /etc/zabbix/zabbix_agentd.d/f6005v3-monitor.conf
   ```

3. Ensure that the main agent configuration includes the additional configuration directory and is configured for active checks:

   ```ini
   Include=/etc/zabbix/zabbix_agentd.d/*.conf
   ServerActive=<ZABBIX_SERVER_OR_PROXY>
   Hostname=<EXACT_ZABBIX_HOST_NAME>
   ```

   `Hostname` must exactly match the host name configured in Zabbix. The template uses active-agent items, so `ServerActive` is required.

4. Restart the agent:

   ```bash
   sudo systemctl restart zabbix-agent
   ```

   With Agent 2, the service is usually named `zabbix-agent2`.

## ONT endpoint and credentials

The script has no endpoint or credential defaults. It requires `--endpoint`, `--username`, and `--password` on every execution. Set these values in `agent-plugin/f6005v3-monitor.conf` before installing it.

Example for one key:

```ini
UserParameter=f6005-info-raw,/usr/bin/python3 /etc/zabbix/main.py --endpoint "192.168.1.1" --username "USERNAME" --password "PASSWORD" --timeout 10 --info
```

Apply the same pattern to `--pon` and `--lan`. Since the password is visible in the configuration file, restrict access to it with `root:zabbix` ownership and `0640` permissions, and never commit real credentials to the repository. The `--timeout` value limits each HTTP request; increase it only if the ONT is known to respond slowly.
## Local validation

Test the script as the same user that runs the Zabbix agent. Each command must print valid JSON only to standard output.

```bash
sudo -u zabbix python3 /etc/zabbix/main.py --endpoint 192.168.1.1 --username 'USERNAME' --password 'PASSWORD' --info
sudo -u zabbix python3 /etc/zabbix/main.py --endpoint 192.168.1.1 --username 'USERNAME' --password 'PASSWORD' --pon
sudo -u zabbix python3 /etc/zabbix/main.py --endpoint 192.168.1.1 --username 'USERNAME' --password 'PASSWORD' --lan
```

Then test the agent keys:

```bash
sudo zabbix_agentd -t f6005-info-raw
sudo zabbix_agentd -t f6005-pon-raw
sudo zabbix_agentd -t f6005-lan-raw
```

With Agent 2, use `zabbix_agent2 -t` instead of `zabbix_agentd -t`.

## Template import and host linking

1. In Zabbix, open **Data collection -> Templates** and select **Import**.
2. Select [`template/zbx_export_templates.yaml`](template/zbx_export_templates.yaml) and complete the import. The template name is `F6005-Exporter`.
3. Create or open the host representing the Linux machine where the agent is installed. Its Agent interface must point to that machine, not to the ONT IP address.
4. Link the imported template to the host and save it.
5. Wait for the first polling interval, then open **Monitoring -> Latest data**. The raw keys must return JSON; the template's dependent items will display the individual metrics.

If the template provides triggers for optical power, GPON status, LOS, or system resources, adapt their thresholds to your line and your provider's guidance.

## Troubleshooting

- **No data or timeout:** from the agent host, check that `http://<ONT-IP>/` is reachable and that firewall rules, VLANs, and routing allow the connection.
- **Authentication error:** check the endpoint, username, and password. The login process depends on the ONT firmware.
- **Manual test succeeds but agent test fails:** run the command as user `zabbix` and check file permissions, `PATH`, and the `UserParameter` configuration.
- **Missing JSON fields:** a firmware update may change the XML structure or parameter names. Save the output for all three modes and update the template JSONPath expressions and items as needed.

## Security and limitations

- The plugin communicates with the ONT web UI over HTTP. Keep it on a trusted network and do not expose the modem interface to the Internet.
- Each check opens a new session to the ONT. Use reasonable polling intervals to avoid overloading the device.
- Available metrics are limited to the values exposed by the firmware. Different firmware versions may return different data or be incompatible.
- This project targets the ZTE F6005v3; operation with other ZTE models is not guaranteed.

## License

This project is distributed under the license in [`LICENSE`](LICENSE).