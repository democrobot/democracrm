#!/bin/bash
# Locks down the Ubuntu server that runs Democrobot. Safe to run again.
# Usage: sudo deploy/secure-server.sh NETWORK [NETWORK...]
#   NETWORK is a range allowed to reach the server, such as 192.168.1.0/24.
#
# - SSH: keys only, no root login
# - Firewall: SSH, HTTP and HTTPS only, and only from the given networks.
#   That includes ports Docker publishes, which ufw doesn't filter by itself
# - Updates: Docker gets automatic updates too, and the server restarts at
#   04:00 when an update needs it
# - Network settings: ignore routing tricks from other machines
#
# If you lock yourself out, log in on the machine's own console (in Proxmox,
# the VM's Console tab) and run `sudo ufw disable`.
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "Run this with sudo." >&2; exit 1; }
[ $# -gt 0 ] || { echo "usage: sudo deploy/secure-server.sh NETWORK [NETWORK...]" >&2; exit 1; }
for network in "$@"; do
  python3 -c 'import ipaddress, sys; sys.exit(ipaddress.ip_network(sys.argv[1]).version != 4)' "$network" \
    || { echo "Not an IPv4 network: $network" >&2; exit 1; }
done

admin="${SUDO_USER:?run this with sudo from your own account}"
home=$(getent passwd "$admin" | cut -d: -f6)
if [ ! -s "$home/.ssh/authorized_keys" ]; then
  echo "$admin has no SSH key on this server yet, so turning off passwords would lock you out." >&2
  exit 1
fi
interface=$(ip -4 route show default | awk '{print $5; exit}')
[ -n "$interface" ] || { echo "Can't tell which network interface is in use." >&2; exit 1; }

echo "== SSH"
# The first value sshd reads wins, so this has to sort before other files.
cat > /etc/ssh/sshd_config.d/00-democracrm.conf <<EOF
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
AllowUsers $admin
MaxAuthTries 4
X11Forwarding no
AllowAgentForwarding no
EOF
if ! sshd -t; then
  rm /etc/ssh/sshd_config.d/00-democracrm.conf
  echo "The SSH settings weren't accepted, so they were removed." >&2
  exit 1
fi
systemctl reload ssh

echo "== Firewall"
command -v ufw > /dev/null || apt-get install -y ufw
[ -e /etc/ufw/after.rules.before-democracrm ] || cp /etc/ufw/after.rules /etc/ufw/after.rules.before-democracrm
sed -i '/^# BEGIN democracrm$/,/^# END democracrm$/d' /etc/ufw/after.rules
{
  echo '# BEGIN democracrm'
  echo '*filter'
  echo ':DOCKER-USER - [0:0]'
  echo "-A DOCKER-USER -i $interface -m conntrack --ctstate RELATED,ESTABLISHED -j RETURN"
  for network in "$@"; do echo "-A DOCKER-USER -i $interface -s $network -j RETURN"; done
  echo "-A DOCKER-USER -i $interface -j DROP"
  echo 'COMMIT'
  echo '# END democracrm'
} >> /etc/ufw/after.rules
ufw default deny incoming
ufw default allow outgoing
for network in "$@"; do
  ufw allow from "$network" to any port 22 proto tcp
done
ufw --force enable
ufw reload

echo "== Updates"
# shellcheck disable=SC2016
cat > /etc/apt/apt.conf.d/60democracrm <<'EOF'
Unattended-Upgrade::Origins-Pattern { "origin=Docker,archive=${distro_codename}"; };
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "04:00";
EOF

echo "== Network settings"
cat > /etc/sysctl.d/60-democracrm.conf <<'EOF'
net.ipv4.conf.all.send_redirects = 0
net.ipv4.conf.default.send_redirects = 0
net.ipv4.conf.all.accept_redirects = 0
net.ipv4.conf.default.accept_redirects = 0
net.ipv6.conf.all.accept_redirects = 0
net.ipv6.conf.default.accept_redirects = 0
EOF
sysctl --quiet --load /etc/sysctl.d/60-democracrm.conf

echo
echo "== Result"
sshd -T | grep -E '^(passwordauthentication|permitrootlogin|allowusers|x11forwarding) '
ufw status
iptables -S DOCKER-USER
echo "Done. Before closing this window, check that you can log in over SSH from a second one."
