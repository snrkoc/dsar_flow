"""Castrum DPO, module Registre des activités de traitement (planned)."""
import ui

ui.coming_soon('Registre des activités de traitement', 'nLPD art. 12, GDPR art. 30',
               'A register of every processing activity: who processes which data, why, where and for how long.',
               ['Controller identity and contact, and the data protection adviser', 'Purpose, categories of people and of data', 'Recipients and processors', 'Retention period or criteria', 'General description of security measures', 'Disclosure abroad: countries and safeguards', 'Check of the exemption for small organisations (fewer than 250 employees, low risk)'],
               'Builds on data/processing.csv, which the Accès module already reads to answer requests. The register becomes the single source.')
