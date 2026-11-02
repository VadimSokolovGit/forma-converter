"""Изолированный процесс адаптера установленного Microsoft Office (Windows).

DispatchEx создаёт отдельный экземпляр; документы пользователя не закрываются.
Никакие макросы при открытии не выполняются.
"""

import sys


def main(family: str, source: str, output: str, target: str) -> None:
    import pythoncom
    import win32process
    from win32com.client import DispatchEx

    pythoncom.CoInitialize()
    application = None
    document = None
    process_tree = None
    try:
        name = {
            "document": "Word.Application",
            "spreadsheet": "Excel.Application",
            "presentation": "PowerPoint.Application",
        }[family]
        before = set(win32process.EnumProcesses())
        application = DispatchEx(name)
        # COM запускает Office через системную службу, вне дерева Python.
        # При отмене завершаем только новый процесс собственного DispatchEx.
        try:
            from infrastructure.processes.process_tree import WindowsProcessTree

            pid = win32process.GetWindowThreadProcessId(application.Hwnd)[1]
            if pid not in before:
                process_tree = WindowsProcessTree(pid)
        except (OSError, AttributeError):
            pass
        application.AutomationSecurity = 3
        if family == "document":
            application.Visible = False
            application.DisplayAlerts = 0
            document = application.Documents.Open(
                source, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False, Visible=False
            )
            formats = {"pdf": 17, "docx": 16, "doc": 0, "odt": 23, "rtf": 6, "txt": 7}
            document.SaveAs2(output, FileFormat=formats[target], AddToRecentFiles=False, Encoding=65001)
        elif family == "spreadsheet":
            application.Visible = False
            application.DisplayAlerts = False
            application.AskToUpdateLinks = False
            document = application.Workbooks.Open(source, UpdateLinks=0, ReadOnly=True)
            if target == "pdf":
                document.ExportAsFixedFormat(0, output)
            else:
                formats = {"xlsx": 51, "xls": 56, "ods": 60, "csv": 62, "tsv": 20}
                document.SaveAs(output, FileFormat=formats[target])
        else:
            document = application.Presentations.Open(source, ReadOnly=True, Untitled=False, WithWindow=False)
            document.SaveAs(output, {"pdf": 32, "pptx": 24, "ppt": 1, "odp": 35}[target])
    finally:
        if document is not None:
            if family in ("document", "spreadsheet"):
                document.Close(False)
            else:
                document.Close()
        if application is not None:
            application.Quit()
        pythoncom.CoUninitialize()
        if process_tree:
            process_tree.close()


if __name__ == "__main__":
    main(*sys.argv[1:])
