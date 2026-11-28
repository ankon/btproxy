# btproxy RPM spec.
#
# Build from a git checkout (adjust the version):
#
#   git archive --prefix=btproxy-0.1.0/ -o ~/rpmbuild/SOURCES/btproxy-0.1.0.tar.gz HEAD
#   rpmbuild -bb btproxy.spec
#
# The build downloads Go modules (godbus, testify); for fully offline
# builds, run `go mod vendor` and add -mod=vendor to the go commands below.

%global goflags CGO_ENABLED=0
# Go build produces no separate debug sources; skip debug subpackages.
%global debug_package %{nil}

Name:           btproxy
Version:        0.1.0
# Plain release builds use "1". Build with `make rpm` (or pass
# --define 'githash <sha>' --define 'gitstamp <commit-epoch>') to get a
# snapshot release "0.<epoch>.git<sha>": the commit epoch makes snapshots
# monotonically increasing (a bare hash is not orderable — e.g.
# 0.gitcf31128c sorts BELOW 0.gitfff9c15, so dnf refuses to "upgrade"),
# while "0...." still sorts below "1" so a formal release always upgrades
# a git snapshot.
Release:        %{?githash:0.%{?gitstamp:%{gitstamp}.}git%{githash}}%{!?githash:1}%{?dist}
Summary:        ESPHome-native Bluetooth proxy for Home Assistant

License:        MIT
URL:            https://github.com/ankon/btproxy
Source0:        %{url}/archive/v%{version}/%{name}-%{version}.tar.gz

BuildRequires:  golang >= 1.26
Requires:       bluez
Recommends:     avahi
%{?systemd_requires}

%description
btproxy makes a Linux host act as a passive ESPHome Bluetooth proxy for
Home Assistant: it scans for BLE advertisements through the BlueZ D-Bus
API (the system bluetoothd keeps running normally) and serves them to
Home Assistant over the ESPHome native API on TCP 6053.

%prep
%setup -q

%build
# api_gen.go is generated from api.pidl via the tinypbc generator.
%{goflags} go generate ./...
%{goflags} go build -trimpath -ldflags "-s -w -X main.version=%{version}-%{release}" -o bin/btproxy ./cmd/btproxy

%check
%{goflags} go test ./...

%install
install -Dpm0755 bin/btproxy %{buildroot}%{_bindir}/btproxy
# The unit in the source tree points at /usr/local/bin (the manual
# `make install` flow); packaged binaries live in /usr/bin per FHS, so
# rewrite the path when installing the unit into the package.
mkdir -p %{buildroot}%{_unitdir}
sed -e 's|/usr/local/bin/btproxy|%{_bindir}/btproxy|' \
    systemd/btproxy.service > %{buildroot}%{_unitdir}/btproxy.service
# Into firewalld's system services directory: the service definition is
# then known to firewalld without copying to /etc.
install -Dpm0644 systemd/btproxy-firewalld.xml %{buildroot}%{_prefix}/lib/firewalld/services/btproxy.xml

%post
%systemd_post btproxy.service
# Open TCP 6053 for Home Assistant when firewalld is installed: enable the
# shipped btproxy service in the permanent config and reload the running
# daemon (the reload also makes the freshly installed /usr/lib service
# definition visible to it). Without this, HA can discover the proxy via
# mDNS but cannot connect.
if [ -x /usr/bin/firewall-cmd ]; then
    /usr/bin/firewall-cmd --permanent --add-service=btproxy >/dev/null 2>&1 || :
    if [ "$(/usr/bin/firewall-cmd --state 2>/dev/null)" = "running" ]; then
        /usr/bin/firewall-cmd --reload >/dev/null 2>&1 || :
    fi
fi

%preun
%systemd_preun btproxy.service

%postun
%systemd_postun btproxy.service
# On erase (not upgrade), close the port again.
if [ "$1" -eq 0 ] && [ -x /usr/bin/firewall-cmd ]; then
    /usr/bin/firewall-cmd --permanent --remove-service=btproxy >/dev/null 2>&1 || :
    if [ "$(/usr/bin/firewall-cmd --state 2>/dev/null)" = "running" ]; then
        /usr/bin/firewall-cmd --reload >/dev/null 2>&1 || :
    fi
fi

%files
%license LICENSE
%doc README.md
%{_bindir}/btproxy
%{_unitdir}/btproxy.service
%{_prefix}/lib/firewalld/services/btproxy.xml

%changelog
* Sat Nov 28 2026 Andreas Kohn <andreas.kohn@gmail.com> - 0.1.0-1
- Make snapshot releases orderable: embed the commit epoch in Release
  ("0.<epoch>.git<hash>") so `dnf update` upgrades git snapshots reliably
  (a bare hash is not monotonic: 0.gitcf31128c sorts below 0.gitfff9c15).
- Enable the shipped firewalld service (TCP 6053) on install and remove it
  on erase, so Home Assistant can connect without manual firewall steps.

* Fri Oct 23 2026 Andreas Kohn <andreas.kohn@gmail.com> - 0.1.0-1
- Initial packaging.
