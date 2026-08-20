import argparse
import hashlib
import json
import logging
import sys
import time
from xml.etree import ElementTree as ET
from xml.parsers.expat import ExpatError

import requests
import xmltodict


logging.basicConfig(level=logging.WARNING, format="%(asctime)s - %(levelname)s - %(message)s")


def positive_timeout(value):
    timeout = float(value)
    if timeout <= 0:
        raise argparse.ArgumentTypeError("timeout must be greater than zero")
    return timeout


def coerce_values(data):
    for key, value in data.items():
        try:
            data[key] = int(value)
        except (TypeError, ValueError):
            try:
                data[key] = float(value)
            except (TypeError, ValueError):
                pass
    return data


def instance_to_dict(instance):
    return dict(zip(instance["ParaName"], instance["ParaValue"]))


def get_json(session, url, timeout):
    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    return response.json()


def get_session_token(session, endpoint, timeout):
    try:
        response = get_json(session, f"http://{endpoint}/?_type=loginData&_tag=login_entry", timeout)
        return response.get("sess_token")
    except (requests.RequestException, ValueError) as error:
        logging.error("Unable to get the session token: %s", error)
        return None


def get_login_token(session, endpoint, timeout):
    try:
        response = session.get(
            f"http://{endpoint}/?_type=loginData&_tag=login_token", timeout=timeout
        )
        response.raise_for_status()
        return ET.fromstring(response.content).text
    except (requests.RequestException, ET.ParseError) as error:
        logging.error("Unable to get the login token: %s", error)
        return None


def login(session, endpoint, username, password, session_token, login_token, timeout):
    if not session_token or not login_token:
        logging.error("Cannot authenticate without both login tokens")
        return False

    payload = {
        "action": "login",
        "Username": username,
        "Password": hashlib.sha256(f"{password}{login_token}".encode()).hexdigest(),
        "_sessionTOKEN": session_token,
    }

    try:
        response = session.post(
            f"http://{endpoint}/?_type=loginData&_tag=login_entry",
            data=payload,
            timeout=timeout,
        )
        response.raise_for_status()
        login_data = response.json()
        if login_data.get("login_need_refresh"):
            session.get(f"http://{endpoint}/", timeout=timeout).raise_for_status()
        return True
    except (requests.RequestException, ValueError) as error:
        logging.error("Login failed: %s", error)
        return False


def get_menu_data(session, endpoint, view_tag, data_tag, timeout):
    current_unix_time = int(time.time())
    try:
        response = session.get(
            f"http://{endpoint}/?_type=menuView&_tag={view_tag}&Menu3Location=0&_={current_unix_time}",
            timeout=timeout,
        )
        response.raise_for_status()
        response = session.get(
            f"http://{endpoint}/?_type=menuData&_tag={data_tag}&_={current_unix_time}",
            timeout=timeout,
        )
        response.raise_for_status()
        return xmltodict.parse(response.content)
    except (requests.RequestException, ExpatError) as error:
        logging.error("Unable to retrieve menu data: %s", error)
        return None


def get_device_information(session, endpoint, timeout):
    xml_dict = get_menu_data(session, endpoint, "statusMgr", "devmgr_statusmgr_lua.lua", timeout)
    if xml_dict is None:
        return None

    try:
        root = xml_dict["ajax_response_xml_root"]
        device_info = instance_to_dict(root["OBJ_DEVINFO_ID"]["Instance"])
        device_info.update(instance_to_dict(root["OBJ_CPUMEMUSAGE_ID"]["Instance"]))
        device_info.update(instance_to_dict(root["OBJ_POWERONTIME_ID"]["Instance"]))
        return coerce_values(device_info)
    except (KeyError, TypeError, ValueError) as error:
        logging.error("Unable to parse device information: %s", error)
        return None


def get_optical_data(session, endpoint, timeout):
    xml_dict = get_menu_data(session, endpoint, "ponopticalinfo", "optical_info_lua.lua", timeout)
    if xml_dict is None:
        return None

    try:
        root = xml_dict["ajax_response_xml_root"]
        optical_info = {}
        for object_id in (
            "OBJ_LOS_INFO_ID",
            "OBJ_GPONREGSTATUS_ID",
            "OBJ_PON_CATV_ID",
            "OBJ_PON_POWERONTIME_ID",
            "OBJ_PON_OPTICALPARA_ID",
        ):
            optical_info.update(instance_to_dict(root[object_id]["Instance"]))
        return coerce_values(optical_info)
    except (KeyError, TypeError, ValueError) as error:
        logging.error("Unable to parse PON information: %s", error)
        return None


def get_lan_info(session, endpoint, timeout):
    xml_dict = get_menu_data(session, endpoint, "localNetStatus", "status_lan_info_lua.lua", timeout)
    if xml_dict is None:
        return None

    try:
        lan_info = instance_to_dict(
            xml_dict["ajax_response_xml_root"]["OBJ_PON_PORT_BASIC_STATUS_ID"]["Instance"]
        )
        return coerce_values(lan_info)
    except (KeyError, TypeError, ValueError) as error:
        logging.error("Unable to parse LAN information: %s", error)
        return None


def main():
    parser = argparse.ArgumentParser(description="Collect ZTE F6005v3 monitoring data.")
    parser.add_argument("--endpoint", required=True, help="ONT hostname or IP address")
    parser.add_argument("--username", required=True, help="ONT web-interface username")
    parser.add_argument("--password", required=True, help="ONT web-interface password")
    parser.add_argument(
        "--timeout",
        type=positive_timeout,
        default=10,
        help="HTTP request timeout in seconds (default: 10)",
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--lan", action="store_true", help="Return LAN information")
    group.add_argument("--pon", action="store_true", help="Return PON information")
    group.add_argument("--info", action="store_true", help="Return device information")
    args = parser.parse_args()

    with requests.Session() as session:
        session_token = get_session_token(session, args.endpoint, args.timeout)
        login_token = get_login_token(session, args.endpoint, args.timeout)
        if not login(session, args.endpoint, args.username, args.password, session_token, login_token, args.timeout):
            return 1

        if args.lan:
            data = get_lan_info(session, args.endpoint, args.timeout)
        elif args.pon:
            data = get_optical_data(session, args.endpoint, args.timeout)
        else:
            data = get_device_information(session, args.endpoint, args.timeout)

    if data is None:
        return 1

    print(json.dumps(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())