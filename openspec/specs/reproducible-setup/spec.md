# reproducible-setup Specification

## Purpose

Makes sure the app that runs is installed with the same Python and package versions as the app that was tested.

## Requirements

### Requirement: Every package has one exact version
The install list SHALL give one exact version for every package the app needs, including those brought in by others, on
Windows and on Linux. Packages needed only for tests SHALL be listed separately.

#### Scenario: Clean install
- **WHEN** the lists are installed into a new Python 3.12 environment
- **THEN** every installed package is at a listed version, and all tests pass

#### Scenario: Live install
- **WHEN** only the live list is installed
- **THEN** no test tool is installed and the app starts

### Requirement: Python 3.12
The update command and the app SHALL stop on any other Python version with a message naming 3.12.

#### Scenario: Wrong version
- **WHEN** either is started on Python 3.10
- **THEN** it stops and says Python 3.12 is needed
