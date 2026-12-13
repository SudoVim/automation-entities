"""
Wrap a browser, a REST API, or another target so each interaction is logged
on a context.

Subclass Entity (automation_entities.entities), WebBrowser
(automation_entities.web_browser), or RestEntity (automation_entities.rest),
and pass a Context (automation_entities.context). The interaction, request,
and result blocks are what the log records.
"""
