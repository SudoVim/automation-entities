.. _examples:

==============
Example usage
==============

Reference for how callers use the package. The examples are shortened from
real projects. Hosts, account names, paths, and credentials are replaced.
Selectors are a sketch of one page at one time. A miss on a live session
is a selector bug. Read the context log for the xpath that failed.

The routines are whole clients and tasks. :ref:`try-timeout-patterns` is the
specific case of the waits inside them.

.. toctree::
   :maxdepth: 1
   :caption: Routines

   examples/background
   examples/storefront
   examples/search_results
   examples/paginated_index
   examples/catalog
   examples/signed_in_download
   examples/fanout
   examples/logged_assertion
   examples/configuration
   examples/fork
   examples/page_recorder

.. toctree::
   :maxdepth: 2
   :caption: Waits

   examples/try_timeout
