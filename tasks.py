from invoke import task
from src.init_secrets import run_init

@task
def init(c,
         config="config-secrets.yaml",
         out="group_vars/secrets.yaml",
         ansible_cfg_filename="ansible.cfg",
         ansible_vault_password_var_name="ansible_vault_password"):
    """
    Fetch secrets from one or more Vault clusters and write + ansible-vault encrypt secrets file.
    Write ansible-vault password to ~/.ansible/vault_password_<project_name>

    Example:
      invoke init
      invoke init --out=new-dir/secrets.yaml
    """
    result = run_init(c,
                      config_path=config,
                      output_file=out,
                      ansible_cfg_filename=ansible_cfg_filename,
                      ansible_vault_password_var_name=ansible_vault_password_var_name
                      )
    print(result)
