# Turkish synthetic demo

The interface, status labels, validation errors, formulas, API keys and code remain English. New business records use Turkish. Real company names are used only as fictional demo account labels: all sites, addresses, people, certificates, comments, service notes and travel estimates are invented. No affiliation or real operational/employee data is claimed. This distinction is visible throughout the interface.

Run `make seed` explicitly. It invokes `app.seed_demo_tr`; no schema changes or startup seed are needed. The original demo passwords and account ids are retained. New accounts use `DEMO_PASSWORD` on first creation; reruns never replace passwords.

| Synthetic customer label | New fictional facility area | Customer login |
| --- | --- | --- |
| TÜPRAŞ | Körfez / Kocaeli | customer@marmara.test |
| Ford Otomotiv | Gölcük / Kocaeli | customer@aegean.test |
| Star Rafineri | Altınova / Yalova | customer.star@workbalance.test |
| Oyak-Renault | Nilüfer / Bursa | customer.renault@workbalance.test |
| Toyota Otomotiv | Arifiye / Sakarya | customer.toyota@workbalance.test |
| Arçelik | Tuzla / İstanbul | customer.arcelik@workbalance.test |
| TUSAŞ | Çorlu / Tekirdağ | customer.tusas@workbalance.test |
| TPAO | Silivri / İstanbul | customer.tpao@workbalance.test |
| ASELSAN | Pendik / İstanbul | customer.aselsan@workbalance.test |
| Mercedes-Benz Türk | Hadımköy / İstanbul | customer.mercedes@workbalance.test |

| Fictional technician | Start area | Stable login |
| --- | --- | --- |
| Emre Yılmaz | Tuzla / İstanbul | technician@workbalance.test |
| Büşra Kaya | Darıca / Kocaeli | technician.b@workbalance.test |
| Mert Aydın | Dilovası / Kocaeli | technician.c@workbalance.test |
| Zeynep Şahin | Bursa | report.technician@workbalance.test |
| Can Özdemir | Altınova / Yalova | coastal.technician@workbalance.test |
| Elif Demir | İzmit / Kocaeli | elif.demir@workbalance.test |
| Ahmet Çelik | Arifiye / Sakarya | ahmet.celik@workbalance.test |
| Ece Koç | Çorlu / Tekirdağ | ece.koc@workbalance.test |
| Burak Yıldız | Pendik / İstanbul | burak.yildiz@workbalance.test |
| Selin Aksoy | Hadımköy / İstanbul | selin.aksoy@workbalance.test |

Each has a distinct weekly calendar, base, manager-verified specialty and synthetic certificate expiry. Existing verified skill assignments and committed booking windows are preserved; technician B remains below the mandatory CNC general level. New specialist bookable intervals are explicitly future-dated, and a weekly work schedule alone does not imply immediate dispatch availability. No eligibility rule was weakened to make the demo team bookable.

`synthetic-marmara-tr-v1` contains directed estimates between every configured demo base and operational site, including return directions. Its documented grid proxy and asymmetric estimates are synthetic, not measured road times. New company locations use new codes and equipment. Legacy Gebze and İzmir records retain their physical identity, with explicit synthetic/archive names; existing booking locations and original travel directions are retained. A company rename never silently relocates an existing booking.

Only stable reserved demo emails, asset tags and request references are managed. Exact known baseline names/text are translated; custom names/calendars/records are preserved or cause an explicit reconciliation error. Non-demo company-name collisions fail safely. No delete/reset, password replacement, permission-grant overwrite, or foreign-key reassignment is performed. The original seed now resolves renamed customer/site ownership through stable accounts/assets, preventing duplicate legacy companies on rerun.

Existing ServiceEvents, CustomerFeedback and ReportSnapshots are immutable and remain byte-for-byte unchanged, including their original language. Current request summaries can be translated without altering those sources. New Turkish verified history for Elif Demir produces the same published formulas: 6 verified visits, 4/6 supported resolution, 4/5 arrival adherence, 6/6 documentation, 10/12 checklist and 13 rating points across 3 responses. Select October 2026 in Technician analytics. Old historical evidence and user-authored English text are intentionally retained rather than rewritten.
