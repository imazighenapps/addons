# Chorus Pro Bridge (Odoo 19)

Send and track French public-sector invoices to Chorus Pro via PISTE API.

## What this version covers

- PISTE connection per company (qualification/production), OAuth2 credentials, connection test, configurable API paths (submit/status) with defaults.
- Submission linked to customer invoice/partner with EJ (engagement code), service code, recipient code.
- Submit invoice to Chorus Pro API (/deposer/facture endpoint, configurable base URL).
- Automatic status sync cron (hourly) and manual "Sync Status" button.
- Detailed statuses: Draft, Ready, Deposited, In Transit, Made Available to Recipient, Service Done, Mandated/DP Validated, Made Available to Accountant, Registered, Payment in Progress, Completed, Paid, Rejected, Suspended, Error.
- Rejection reason/comment stored on submission and visible on invoice.
- Engagement/service/recipient codes on partner and invoice, propagated to submission.
- Status history log with raw Chorus status and message.
- Multi-company rules, access groups, chatter.

## Official references used

- PISTE OAuth2/API help (dev.chorus-pro.gouv.fr, KB0011554): OAuth token URLs, Authorization: Bearer, cpro-account: base64(logintechnique:password).
- CPPStatut invoice status codes (FEN1200A/CPPStatut_V1_18.xsd): 01 D?pos?e, 02 En cours d'acheminement, 03 Mise ? disposition destinataire, 04/05 Rejet?e, 06 Suspendue, 07 Service fait, 08 Mandat?e/DP valid?e, 09 Mise ? disposition comptable, 10 Comptabilis?e, 11 Mise en paiement, 12 Compl?t?e.

## Important

Chorus Pro/PISTE contracts and endpoint paths can vary by environment and API version. Validate endpoint paths and payload mapping in **PISTE qualification/sandbox** before production. The API client is configurable (oauth_url, pi_base_url) and uses stdlib urllib only.

## Installation

1. Install module in Odoo 19.
2. Configure a Chorus Pro connection (PISTE credentials, technical account).
3. Test connection and activate.
4. On a posted customer invoice, fill Chorus codes and click **Send to Chorus Pro**.
