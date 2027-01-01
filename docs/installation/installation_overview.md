# Installation Overview

!!! warning
    
    Development of DemocraCRM is in a very early stage, and the platform is not yet suitable for anything but tesing at
    this point. The database schema and API are still very unstable and subject to significant changes until further
    notice.

## With Docker (recommended)

[Docker on One Server](docker_server.md) sets up everything on a single Ubuntu server, with HTTPS and backups.

## Without Docker

DemocraCRM is powered by a collection of open source tools and resources, each of which will be separately installed and
configured using the following sequence:

1. [Ubuntu Linux](ubuntu_linux.md)
2. [PostgreSQL Database](postgresql_database.md)
3. [DemocraCRM Application](democracrm_app.md)
4. [Gunicorn](gunicorn.md)
5. [NGINX Web Server](nginx_web_server.md)