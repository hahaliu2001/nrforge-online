# nrforge-online

Run tests of NRForge, a complete 5G standalone system in software, and read the results: **https://hahaliu2001.github.io/nrforge-online/**

## NRForge: a complete 5G system from the core to the UE

NRForge is an end-to-end 5G standalone (SA) system. I did all the work on my own with the assistance of Claude AI, from design and implementation to tests and documentation. The core, the gNB and the UE, with the physical layers of both ends and the RF simulator, are all my own code and do not depend on third-party 5G software.

| Part | Content |
|---|---|
| NRForge-5GC | The core: AMF (registration, authentication and mobility management), SMF (session management), UDM (subscription and authentication data), UPF (user plane forwarding) |
| NRForge-RAN | The gNB: CU-CP, CU-UP and DU, from RRC to MAC and scheduling |
| NRForge-PHY | The physical layers of the gNB and the UE; that of the gNB is split according to O-RAN 7.2x |
| RF simulator | Takes the place of radio equipment and simulates noise, delay, frequency offset, multipath fading and interference |
| NRForge-UE | The UE: the protocol stack from NAS and RRC to MAC. It runs in two ways |

The two ways to run NRForge-UE:

- **Without a physical layer:** Transport blocks are exchanged directly with the DU through a simulated PHY, without a waveform. It starts fast and needs few resources, and is especially suitable for testing the 5GC, the CU and the MAC of the DU.
- **With a physical layer:** The physical layer of the UE is added, and real waveforms are sent and received through the RF simulator. It is for testing the whole chain including the PHY, for example MIMO and fading channels.

The whole system has been tested end to end, including registration, data transfer, handover, paging and error handling. It also interworks with third-party software:

- **Core:** Open5GS and free5GC
- **gNB:** OCUDU, OpenAirInterface (OAI) and UERANSIM (a simulated gNB without a physical layer)
- **UE:** OpenAirInterface (OAI)-UE and UERANSIM

It is for learning, simulation, development and interworking tests; it is not commercial equipment.

## This repository

A request is an issue with the title `Run <case>`. GitHub Actions runs the case on a new computer and posts the result as a comment; the page shows it. The programs are not public.

| File | Content |
|---|---|
| `open.txt` | The cases that everyone can run |
| `slow.txt`, `times.txt` | The cases that are too slow for the computers of GitHub, and the seconds that the others need there |
| `results/` | A result of each case that is there already; its capture is in the releases (`tools/captures.py`) |
| `tools/publish.py` | After `./lab regression` at home: uploads the new captures, takes the results and builds the site |
| `lab.txt` | The commit of the test system that the runs use |
| `docs/` | The site, written by `python3 tools/build.py LAB`; do not edit it |
| `tools/thirdparty.py` | Installs the third-party software of a case |
| `web/` | What the site has in place of the server of the test system |
| `tools/` | The generator, the handling of requests, and trials of cases before they are opened |

To look at the site before it is published: `python3 tools/preview.py`. Tests: `python3 tests/test_request.py`
