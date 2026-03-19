# Example Ansible Project

## Overview

This ansible project was made as an example of ansible-init script use and an example of project structure.

### Project Structure
Please follow the structure below to ensure consistency and correct script execution.
```
ansible_project/
├── group_vars/
│   ├── all.yaml                # Common variables for all hosts
│   └── secrets.yaml            # Secrets encrypted by vault
├── host_vars/
│   └── <hostname>.yaml         # Variables specific for a host
├── inventories/
│   ├── inventory-a/
│   │   ├── inventory.yaml      # Inventory example with static host addresses.
│   │   └── group_vars/
│   │       └── all.yaml        # Variables specific for inventory-a hosts
│   └── inventory-b/
│       ├── inventory.yaml      # Inventory example with dynamic AWS host discovery.
│       └── group_vars/
│           └── all.yaml        # Variables specific for inventory-b hosts
├── roles/
│   └── <role_name>/
│       ├── tasks/
│       │   └── main.yaml      # Tasks for the role
│       ├── handlers/
│       │   └── main.yaml      # Handlers for the role
│       ├── files/             # Static files for the role
│       └── templates/         # Jinja2 templates for the role
├── playbooks/
│   ├── playbook-a
│   └── playbook-b
├── src/
│   └── init_secrets.py       # ansible-init script code logic.
├── ansible.cfg               # Ansible configuration.
├── config-secrets.yaml       # Secrets to pull from Vault. Config for ansible-init script.
├── Pipfile                   # Pipenv configuration
├── Pipfile.lock              # Pipenv active configuration
├── README.md                 # This file
├── requirements.yaml         # Requirements for ansible-galaxy. External roles.
└── tasks.py                  # ansible-init script entry point. Declares available commands.
```

### How to run
This project uses a custom Python-script to automatically retrieve secrets from Vault and save them in an encrypted file.
For the script to work, you need to have OIDC access to Vault.

From the project root:

1. `pipenv install`

2. `pipenv shell`

3. `inv init`

4. `ansible-galaxy install -r requirements.yml`

This will save ansible-vault password to a file specified in `ansible.cfg` and generate group_vars/secrets.yaml. If you
need to modify which secrets are pulled, edit the `config-secrets.yaml` file. 

Once the secrets are initialized:

`ansible-playbook playbooks/<playbook> -i inventories/<inventory>/inventory.yaml -t <tag1,tag2>`

Example:

`ansible-playbook playbooks/playbook-a.yaml -i inventories/inventory-a/inventory.yaml -t role-a`

`ansible-playbook playbooks/playbook-b.yaml -i inventories/inventory-b/inventory.yaml -t role-b`
