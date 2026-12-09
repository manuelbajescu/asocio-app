-- Local testing only: one database and one role per instance.
CREATE ROLE asocio_exemplu LOGIN PASSWORD 'local-exemplu';
CREATE DATABASE asocio_exemplu OWNER asocio_exemplu;
CREATE ROLE asocio_demo LOGIN PASSWORD 'local-demo';
CREATE DATABASE asocio_demo OWNER asocio_demo;
