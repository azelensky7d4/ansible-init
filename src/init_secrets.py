import os
from dataclasses import dataclass
from pathlib import Path
from yaml import safe_load, safe_dump
from hvac import Client
from configparser import ConfigParser


@dataclass(frozen=True)
class SecretSpec:
    """Variable name, Vault path, and field to read."""
    var_name: str
    path: str
    key: str
    set_env_var: bool = False


@dataclass(frozen=True)
class VaultSpec:
    """Vault address, required AWS profile, and the list of secrets to read from it."""
    address: str
    oidc_path: str
    secrets: list[SecretSpec]


def load_secrets_config_yaml(config_path: str) -> dict:
    """
    Load YAML secrets config file into a python dict.

    :param config_path: Path to the secrets config YAML file.
    :return: Python dict with config for each vault address.
    """
    with open(config_path, "r", encoding="utf-8") as f:
        data = safe_load(f)

    if not data or data == {}:
        return {}

    # Basic validation of the new structure
    for vault_addr, config in data.items():
        if not isinstance(config, dict):
            raise ValueError(f"Configuration for {vault_addr} must be a dictionary.")

        if "oidc_path" not in config:
            raise ValueError(f"Missing 'oidc_path' for {vault_addr}.")
        elif not isinstance(config["oidc_path"], str):
            raise ValueError(f"oidc_path for {vault_addr} must be a non-empty string.")

        if "secrets" not in config:
            raise ValueError(f"Missing 'secrets' dictionary for {vault_addr}.")
        elif not isinstance(config["secrets"], dict):
            raise ValueError(f"secrets for {vault_addr} must be a dictionary.")

        for var_name, secret_data in config["secrets"].items():
            if not isinstance(secret_data, dict):
                raise ValueError(f"Secret '{var_name}' definition must be a dictionary.")
            if "path" not in secret_data or "key" not in secret_data:
                raise ValueError(f"Secret '{var_name}' must contain 'path' and 'key'.")
    return data


def parse_secrets_config(data: dict) -> list[VaultSpec]:
    """
    Convert secrets config dict into a list of VaultSpec objects.

    :param data: Secrets config dict.
    :return: List of VaultSpec objects.
    """
    vault_specs = []
    for vault_addr, config in data.items():
        new_vault_spec = VaultSpec(address=vault_addr, oidc_path=config["oidc_path"], secrets=[])
        vault_specs.append(new_vault_spec)
        for var_name, secret_config in config["secrets"].items():
            new_secret_spec = SecretSpec(
                var_name=var_name,
                path=secret_config["path"],
                key=secret_config["key"],
                set_env_var=secret_config.get("set_env_var", False))
            new_vault_spec.secrets.append(new_secret_spec)
    return vault_specs


def build_vault_client(vault_addr: str) -> Client:
    """
    Create a HashiCorp Vault client for the specified Vault address.

    :param vault_addr: Vault address.
    :return: Vault hvac client.
    """
    return Client(url=f"https://{vault_addr}")


def oidc_vault_cli_login(vault_spec: VaultSpec, c) -> str:
    """
    Log in to the specified Vault using Vault CLI and OIDC method.

    :param vault_spec: Vault to log in to.
    :param c: Context shell.
    :return: Vault token.
    """
    print(f"Logging into {vault_spec.address} with OIDC, check your browser...")
    cmd = (
        f"vault login "
        f"-no-print "
        f"-address=https://{vault_spec.address} "
        f"-method=oidc "
        f"-path={vault_spec.oidc_path}"
    )
    try:
        c.run(cmd, hide=True)
    except Exception as e:
        raise RuntimeError(f"Failed to login to Vault using OIDC: {e}")
    token = Path.home().joinpath(".vault-token").read_text("utf-8").strip()
    if not token:
        raise RuntimeError("Cloud not find Vault token in ~/.vault-token.")
    return token

def read_secret_field(vault_client: Client, path: str, key: str) -> str:
    """
    Read a secret field value from Vault.

    :param vault_client: Vault client to connect to.
    :param path: Path to secret.
    :param key: Field from secret to read.
    :return: Secret field value.
    """
    try:
        resp = vault_client.read(path)
    except Exception as e:
        raise RuntimeError(f"Failed to read path '{path}': {e}")

    if not resp or "data" not in resp:
        raise RuntimeError(f"No data found at path '{path}'.")
    else:
        data = resp["data"]
        if "data" in data and isinstance(data["data"], dict):
            secret_values = data["data"]
        else:
            secret_values = data

        if key not in secret_values:
            raise KeyError(f"Key '{key}' not found in secret at '{path}'. Available keys: {list(secret_values.keys())}")

    return str(secret_values[key])


def retrieve_secrets(config: list[VaultSpec], c) -> dict:
    """
    Retrieve all secrets from all specified Vaults and return them as a dict.

    :param config: List of VaultSpec objects.
    :param c: Context shell.
    :return: Dict of secret variable names and values.
    """
    collected_secrets = {}

    for vault_spec in config:
        vault_client = build_vault_client(vault_spec.address)
        vault_client.token = oidc_vault_cli_login(vault_spec, c)
        for secret_spec in vault_spec.secrets:
            try:
                var_name = secret_spec.var_name
                value = read_secret_field(vault_client, secret_spec.path, secret_spec.key)
                print(f"Loaded variable: {var_name} {' (vault password)' if var_name == 'ansible_vault_password' else ''}")
                collected_secrets[var_name] = value
            except Exception as e:
                raise RuntimeError(f"Error loading {secret_spec.var_name}: {e}")
    return collected_secrets


def write_secrets_to_file(secrets: dict, output_file: str, ansible_vault_password_var_name: str) -> None:
    """
    Write secrets to a secrets file. Exclude ansible_vault_password from the output file.

    :param secrets: Dict with secret variable names and values.
    :param output_file: Where to write secrets.
    :param ansible_vault_password_var_name: Exclude ansible_vault_password from the output file.
    :return: None. Only writes to file.
    """
    secrets_to_write = {k: v for k, v in secrets.items() if k != ansible_vault_password_var_name}
    with open(output_file, "w") as f:
        safe_dump(secrets_to_write, f, default_flow_style=False)


def create_ansible_vault_password_file(secrets: dict, vault_password_file: str, ansible_vault_password_var_name: str) -> None:
    """
    Create a file containing the vault password.

    :param secrets: Secrets retrieved from Vault. Should contain ansible_vault_password.
    :param vault_password_file: Where to store vault password.
    :param ansible_vault_password_var_name: What variable to look for in secrets.
    :return: None. Only writes to the password.
    """
    if ansible_vault_password_var_name not in secrets.keys():
        raise KeyError(f"No variable {ansible_vault_password_var_name} found in secrets. Can not proceed.")
    else:
        vault_pass = secrets[ansible_vault_password_var_name]
        with open(vault_password_file, "w") as password_file:
            password_file.write(f"{vault_pass}\n")


def encrypt_secrets(c, output_file: str) -> None:
    """
    Encrypt secrets file using ansible-vault.

    :param c: Context shell.
    :param output_file: Which file to encrypt.
    :return: None. Encrypts the secrets file in place.
    """
    c.run(f"ansible-vault encrypt {output_file}")


def get_vault_password_file(ansible_cfg_filename) -> str:
    """
    Retrieve ansible vault password file name from ansible.cfg.

    :param ansible_cfg_filename: Name of the ansible config file.
    :return: Absolute path to the vault password file.
    """
    config = ConfigParser()

    if not os.path.exists(ansible_cfg_filename):
        raise FileNotFoundError(f"Ansible config file not found: {ansible_cfg_filename}")

    config.read(ansible_cfg_filename)

    if not config.has_section("defaults"):
        raise ValueError("Ansible config file does not have [defaults] section")

    if not config.has_option("defaults", "vault_password_file"):
        raise ValueError("Ansible config file does not have vault_password_file set in [defaults] section")

    value = config.get("defaults", "vault_password_file").strip()
    value = os.path.expandvars(value)
    value = os.path.expanduser(value)
    return value


def run_init(c, config_path: str, output_file: str, ansible_cfg_filename: str, ansible_vault_password_var_name: str) -> str:
    """
    Main entry point for init command.

    :param ansible_cfg_filename: Ansible config filename.
    :param c: Context shell.
    :param config_path: YAML config file with Vault addresses and secrets to retrieve.
    :param output_file: Where to write retrieved secrets.
    :param ansible_vault_password_var_name: Under which variable to look for vault password.
    :return: Bool success/failure. Writes secrets to a file and encrypts it.
    """
    try:
        loaded_yaml = load_secrets_config_yaml(config_path)
        if loaded_yaml == {}:
            return f"No Vault configs found in '{config_path}'. Skipping secrets initialization."

        config = parse_secrets_config(loaded_yaml)

        collected_secrets = retrieve_secrets(config, c)

        vault_password_file = get_vault_password_file(ansible_cfg_filename)

        create_ansible_vault_password_file(collected_secrets, vault_password_file, ansible_vault_password_var_name)

        write_secrets_to_file(collected_secrets, output_file, ansible_vault_password_var_name)

        encrypt_secrets(c, output_file)

        return "Secrets successfully initialized."
    except Exception as e:
        raise RuntimeError(f"An error occurred while trying to initialize secrets: {e}")
