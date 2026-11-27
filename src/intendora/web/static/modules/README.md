Each page part is one file here, `<name>_<slice>.js`, with its own `.css` if it needs one; `/page-modules.js` imports every `.js` in file-name order.
A file whose name starts with an underscore is left out; a module mounts itself inside `#modules` and never edits `index.html`, `page.js` or `page.css`.
