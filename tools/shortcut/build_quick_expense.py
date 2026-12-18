"""Build the «Aurum: трата» iOS shortcut (unsigned .shortcut plist).

Back Tap (Settings → Accessibility → Touch → Back Tap → Double Tap) runs it:
it asks «Что купил?» and «Сколько?», posts them to POST /api/quick/expense
with the personal quick-entry key (Settings → «Быстрая запись с iPhone»)
and shows the server's answer as a notification. The server takes the
category and account from the last same-name expense.
With --pick it also gets the category and account lists
from POST /api/quick/options (the last same-name expense's pick first)
and lets the user choose both before posting.

The server URL and the key are arguments, never part of the repository:
    python build_quick_expense.py --server https://example.com --key aq_... -o out/Aurum-unsigned.shortcut
Without --key the shortcut asks for the key once on import.
Add --pick for the version with category/account pickers.
Sign on a Mac (in Terminal.app):
    shortcuts sign --mode anyone -i out/Aurum-unsigned.shortcut -o out/Aurum.shortcut
"""
from __future__ import annotations

import argparse
import plistlib
import uuid
from pathlib import Path

NAME = "Aurum: трата"
OBJ = "￼"


def uid() -> str:
    return str(uuid.uuid4()).upper()


def out(u: str, name: str) -> dict:
    return {"Type": "ActionOutput", "OutputUUID": u, "OutputName": name}


def attach(v: dict) -> dict:
    return {"Value": v, "WFSerializationType": "WFTextTokenAttachment"}


def tokens(*parts) -> dict:
    """Text with variables: parts are str or variable dicts."""
    s, rng = "", {}
    for p in parts:
        if isinstance(p, str):
            s += p
        else:
            rng[f"{{{len(s.encode('utf-16-le')) // 2}, 1}}"] = p
            s += OBJ
    return {"Value": {"string": s, "attachmentsByRange": rng}, "WFSerializationType": "WFTextTokenString"}


def fields(*pairs) -> dict:
    return {"Value": {"WFDictionaryFieldValueItems": [
        {"WFItemType": 0, "WFKey": tokens(k), "WFValue": v if isinstance(v, dict) else tokens(v)} for k, v in pairs
    ]}, "WFSerializationType": "WFDictionaryFieldValue"}


def act(ident: str, **params) -> dict:
    return {"WFWorkflowActionIdentifier": ident, "WFWorkflowActionParameters": params}


def build(server: str, key: str | None, pick: bool = False) -> dict:
    api = server.rstrip("/") + "/api/quick"
    u_key, u_desc, u_amt, u_opt, u_cats, u_cat, u_accs, u_acc, u_now, u_date, u_post, u_msg, u_err, u_oerr = (
        uid() for _ in range(14)
    )
    g_opts, g_ok = uid(), uid()
    auth = fields(("Authorization", tokens("Bearer ", out(u_key, "Text"))))
    a = [
        # 0: the key (import question fills it when not baked in)
        act("is.workflow.actions.gettext", UUID=u_key, WFTextActionText=key or ""),
        act("is.workflow.actions.ask", UUID=u_desc, WFAskActionPrompt="Что купил?", WFInputType="Text"),
        act("is.workflow.actions.ask", UUID=u_amt, WFAskActionPrompt="Сколько?", WFInputType="Number"),
    ]
    picks = []
    if pick:
        picks = [("category", tokens(out(u_cat, "Chosen Item"))), ("account", tokens(out(u_acc, "Chosen Item")))]
        a += [
            # both lists, the last same-name expense's category/account first
            act("is.workflow.actions.downloadurl", UUID=u_opt, WFURL=api + "/options", WFHTTPMethod="POST",
                WFHTTPBodyType="JSON", ShowHeaders=True, WFHTTPHeaders=auth,
                WFJSONValues=fields(("description", tokens(out(u_desc, "Provided Input"))))),
            act("is.workflow.actions.getvalueforkey", UUID=u_cats, WFDictionaryKey="categories",
                WFInput=attach(out(u_opt, "Contents of URL"))),
            # no lists (wrong key, server down) → say why and stop instead of an empty picker
            act("is.workflow.actions.conditional", WFControlFlowMode=0, GroupingIdentifier=g_opts, WFCondition=101,
                WFInput={"Type": "Variable", "Variable": attach(out(u_cats, "Dictionary Value"))}),
            act("is.workflow.actions.getvalueforkey", UUID=u_oerr, WFDictionaryKey="detail",
                WFInput=attach(out(u_opt, "Contents of URL"))),
            act("is.workflow.actions.notification", WFNotificationActionTitle="Aurum: не записано",
                WFNotificationActionBody=tokens(out(u_oerr, "Dictionary Value")), WFNotificationActionSound=True),
            act("is.workflow.actions.exit"),
            act("is.workflow.actions.conditional", WFControlFlowMode=2, GroupingIdentifier=g_opts),
            act("is.workflow.actions.choosefromlist", UUID=u_cat, WFChooseFromListActionPrompt="Категория",
                WFChooseFromListActionSelectMultiple=False, WFInput=attach(out(u_cats, "Dictionary Value"))),
            act("is.workflow.actions.getvalueforkey", UUID=u_accs, WFDictionaryKey="accounts",
                WFInput=attach(out(u_opt, "Contents of URL"))),
            act("is.workflow.actions.choosefromlist", UUID=u_acc, WFChooseFromListActionPrompt="С какого счёта",
                WFChooseFromListActionSelectMultiple=False, WFInput=attach(out(u_accs, "Dictionary Value"))),
        ]
    a += [
        # the phone's date, so a purchase after midnight lands on the right day
        act("is.workflow.actions.date", UUID=u_now, WFDateActionMode="Current Date"),
        act("is.workflow.actions.format.date", UUID=u_date, WFDateFormatStyle="Custom", WFDateFormat="yyyy-MM-dd",
            WFDate=tokens(out(u_now, "Date"))),
        act("is.workflow.actions.downloadurl", UUID=u_post, WFURL=api + "/expense", WFHTTPMethod="POST",
            WFHTTPBodyType="JSON", ShowHeaders=True, WFHTTPHeaders=auth,
            WFJSONValues=fields(
                ("description", tokens(out(u_desc, "Provided Input"))),
                ("amount", tokens(out(u_amt, "Provided Input"))),
                ("date", tokens(out(u_date, "Formatted Date"))),
                *picks,
            )),
        act("is.workflow.actions.getvalueforkey", UUID=u_msg, WFDictionaryKey="message",
            WFInput=attach(out(u_post, "Contents of URL"))),
        # 100 = "has any value": recorded → the server's line; otherwise its reason
        act("is.workflow.actions.conditional", WFControlFlowMode=0, GroupingIdentifier=g_ok, WFCondition=100,
            WFInput={"Type": "Variable", "Variable": attach(out(u_msg, "Dictionary Value"))}),
        act("is.workflow.actions.notification", WFNotificationActionTitle="Aurum",
            WFNotificationActionBody=tokens(out(u_msg, "Dictionary Value")), WFNotificationActionSound=False),
        act("is.workflow.actions.conditional", WFControlFlowMode=1, GroupingIdentifier=g_ok),
        act("is.workflow.actions.getvalueforkey", UUID=u_err, WFDictionaryKey="detail",
            WFInput=attach(out(u_post, "Contents of URL"))),
        act("is.workflow.actions.notification", WFNotificationActionTitle="Aurum: не записано",
            WFNotificationActionBody=tokens(out(u_err, "Dictionary Value")), WFNotificationActionSound=True),
        act("is.workflow.actions.conditional", WFControlFlowMode=2, GroupingIdentifier=g_ok),
    ]
    return {
        "WFWorkflowClientVersion": "3600.0.0",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": 2071128575, "WFWorkflowIconGlyphNumber": 59649},
        "WFWorkflowImportQuestions": [] if key else [{
            "ActionIndex": 0, "Category": "Parameter", "ParameterKey": "WFTextActionText", "DefaultValue": "",
            "Text": "Ключ быстрой записи: Aurum → Настройки → «Быстрая запись с iPhone» → «Выпустить ключ»"}],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowTypes": [],
        "WFQuickActionSurfaces": [],
        "WFWorkflowHasShortcutInputVariables": False,
        "WFWorkflowHasOutputFallback": False,
        "WFWorkflowActions": a,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--server", required=True, help="Aurum address, e.g. https://example.com")
    ap.add_argument("--key", help="bake the quick-entry key in (personal copy; keep it out of git)")
    ap.add_argument("--pick", action="store_true", help="also choose the category and account from lists")
    ap.add_argument("-o", "--output", required=True, type=Path)
    args = ap.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(plistlib.dumps(build(args.server, args.key, args.pick), fmt=plistlib.FMT_BINARY))
    print(args.output)


if __name__ == "__main__":
    main()
