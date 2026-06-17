# General approach
We use [kubernetes](https://kubernetes.io/docs/setup) and [helm](https://helm.sh/docs/intro/install).

## Install helm
        mkdir -p /tmp/textbook
        cd /tmp/textbook
        wget https://get.helm.sh/helm-v4.2.1.tar.gz
        tar -axf helm.tar.gz
        install -o root -g root -m 0755 linux-amd64/helm /usr/local/bin/helm
        cd /tmp
        rm -fr /tmp/textbook
        https://helm.sh/docs/intro/install

# Encryption at rest
Some of value files may contain secrets. We still want to store them in git so we have to encrypt them. To do so we leverage [SOPS](https://getsops.io/docs/) and [helm-secrets plugin](https://github.com/jkroepke/helm-secrets/wiki/Installation).

## Configure encryption

        cd ~/.ssh
        ssh-keygen -f textbook-infra-vault-key -N

        mkdir -p /tmp/textbook
        cd /tmp/textbook
        wget https://github.com/getsops/sops/releases/download/v3.13.1/sops-v3.13.1.linux.amd64
        sudo install -o root -g root -m 0755 sops-v3.13.1.linux.amd64 /usr/local/bin/sops

        cat <<'__' >> ~/.bashrc
        export SOPS_AGE_RECIPIENTS="$(cat ~/.ssh/textbook-infra-vault-key.pub)"
        export SOPS_AGE_SSH_PRIVATE_KEY_CMD='bash -ec "cat ~/.ssh/textbook-infra-vault-key"'
        __
        . ~/.bashrc

        wget https://github.com/jkroepke/helm-secrets/releases/download/v4.7.7/secrets-4.7.7.tgz
        helm plugin install secrets-4.7.7.tgz --verify=false

        wget https://github.com/jkroepke/helm-secrets/releases/download/v4.7.7/secrets-getter-4.7.7.tgz
        helm plugin install secrets-getter-4.7.7.tgz --verify=false

        wget https://github.com/jkroepke/helm-secrets/releases/download/v4.7.7/secrets-post-renderer-4.7.7.tgz
        helm plugin install secrets-post-renderer-4.7.7.tgz --verify=false

        cd /tmp
        rm -fr /tmp/textbook

        helm plugin list


## Check encryption
        cd <textbook-project root>
        cd deployment
        
        # see encrypted file as is
        cat values/dev/secrets.yaml
        
        # decrypt, edit, encrypt again
        sops edit values/dev/secrets.yaml

        # render as is, will show wrong values
        helm template whatever charts/secrets --dry-run=client -f values/dev/all.yaml -f values/dev/secrets.yaml

        # automatically decrypt, then render
        # NOTE: this is same command wrapped with "secrets" argument.
        helm secrets template whatever charts/secrets --dry-run=client -f values/dev/all.yaml -f values/dev/secrets.yaml

        # automatically decrypt, then render
        # NOTE: this is same command, we just use secrets:// schema for files we know are encrypted
        helm template whatever charts/secrets --dry-run=client -f values/dev/all.yaml -f secrets://values/dev/secrets.yaml


