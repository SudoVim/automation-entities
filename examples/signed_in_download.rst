====================
A signed-in download
====================

A member site logs in through the browser, then copies the session cookies
onto a ``requests`` session so later file downloads send the same login.
Passwords go in as :class:`~automation_entities.utils.SecretString` so
:func:`~automation_entities.entities.describe` prints asterisks instead of the
secret. The values below are placeholders.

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
            if self._signed_in:
                return
            self.get("https://members.example/sign-in")
            form = self.get_element("//form")
            form.get_element(".//input[@id='username']").send_keys(username)
            form.get_element(".//input[@id='password']").send_keys(password)
            form.get_element(".//button[.='Sign in']").click()
            self._signed_in = True

        def fetch(self, url: str) -> requests.Response:
            self.sign_in("member", SecretString("password"))
            session = requests.Session()
            for cookie in self.driver.get_cookies():
                session.cookies.set(cookie["name"], cookie["value"])
            return session.get(url, allow_redirects=True)

