====================
A signed-in download
====================

A member site logs in through the browser, then downloads with that same
session. :meth:`~automation_entities.web_browser.WebBrowser.raw_request`
copies the browser user agent, cookies, origin, and referer onto the
request. :meth:`~automation_entities.web_browser.WebBrowser.download_file` is
that GET plus writing the body to a path. Passwords go in as
:class:`~automation_entities.utils.SecretString` so
:func:`~automation_entities.entities.describe` prints asterisks instead of the
secret. The values below are placeholders.

A relative path is joined to the browser's base URL. An absolute URL is used
as given. Use ``raw_request`` when the caller needs the response, and
``download_file`` when the bytes belong in a file.

.. code-block:: python

    import requests

    from automation_entities.context import Context
    from automation_entities.utils import SecretString
    from automation_entities.web_browser import WebBrowser


    class MemberSite(WebBrowser):
        def __init__(self, context: Context):
            super().__init__(context, "https://members.example")
            self._signed_in = False

        def sign_in(self, username: str, password: SecretString) -> None:
            # SecretString so a logged call prints asterisks, not the password.
            if self._signed_in:
                return
            self.get("https://members.example/sign-in")
            form = self.get_element("//form")
            form.get_element(".//input[@id='username']").send_keys(username)
            form.get_element(".//input[@id='password']").send_keys(password)
            form.get_element(".//button[.='Sign in']").click()
            self._signed_in = True

        def fetch(self, url: str) -> requests.Response:
            # raw_request copies the browser user agent, cookies, origin, and
            # referer. A relative url is joined to the base URL.
            self.sign_in("member", SecretString("password"))
            return self.raw_request("GET", url, allow_redirects=True)

        def save(self, url: str, filepath: str) -> None:
            # download_file is raw_request("GET") plus writing the body to filepath.
            self.sign_in("member", SecretString("password"))
            self.download_file(url, filepath)
