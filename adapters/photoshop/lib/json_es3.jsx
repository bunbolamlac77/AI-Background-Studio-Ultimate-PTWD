// json_es3.jsx — JSON parse/stringify cho ExtendScript (ES3, không có JSON toàn cục).
// Parse đệ quy theo RFC 8259, KHÔNG dùng eval (RULES.md mục 3.10).
// Dùng: #include "lib/json_es3.jsx" → JSONES3.parse(text), JSONES3.stringify(value)

var JSONES3 = (function () {
    function parse(text) {
        var i = 0;
        function err(msg) {
            throw new Error("JSON lỗi tại " + i + ": " + msg);
        }
        function ws() {
            var c;
            while (i < text.length) {
                c = text.charAt(i);
                if (c === " " || c === "\t" || c === "\n" || c === "\r") {
                    i++;
                } else {
                    break;
                }
            }
        }
        function str() {
            var out = "", c, h;
            i++; // bỏ "
            while (i < text.length) {
                c = text.charAt(i++);
                if (c === "\"") {
                    return out;
                }
                if (c === "\\") {
                    c = text.charAt(i++);
                    if (c === "\"" || c === "\\" || c === "/") { out += c; }
                    else if (c === "b") { out += "\b"; }
                    else if (c === "f") { out += "\f"; }
                    else if (c === "n") { out += "\n"; }
                    else if (c === "r") { out += "\r"; }
                    else if (c === "t") { out += "\t"; }
                    else if (c === "u") {
                        h = text.substr(i, 4);
                        if (!/^[0-9a-fA-F]{4}$/.test(h)) { err("\\u sai"); }
                        out += String.fromCharCode(parseInt(h, 16));
                        i += 4;
                    } else { err("escape sai"); }
                } else {
                    if (c.charCodeAt(0) < 0x20) { err("ký tự điều khiển trong chuỗi"); }
                    out += c;
                }
            }
            err("chuỗi chưa đóng");
        }
        function num() {
            var m = /^-?(0|[1-9]\d*)(\.\d+)?([eE][+\-]?\d+)?/.exec(text.substr(i));
            if (!m) { err("số sai"); }
            i += m[0].length;
            return parseFloat(m[0]);
        }
        function lit(word, val) {
            if (text.substr(i, word.length) !== word) { err("giá trị sai"); }
            i += word.length;
            return val;
        }
        function value() {
            ws();
            var c = text.charAt(i);
            if (c === "{") { return obj(); }
            if (c === "[") { return arr(); }
            if (c === "\"") { return str(); }
            if (c === "t") { return lit("true", true); }
            if (c === "f") { return lit("false", false); }
            if (c === "n") { return lit("null", null); }
            return num();
        }
        function obj() {
            var o = {}, k;
            i++;
            ws();
            if (text.charAt(i) === "}") { i++; return o; }
            while (true) {
                ws();
                if (text.charAt(i) !== "\"") { err("cần khoá chuỗi"); }
                k = str();
                ws();
                if (text.charAt(i++) !== ":") { err("cần ':'"); }
                o[k] = value();
                ws();
                c = text.charAt(i++);
                if (c === "}") { return o; }
                if (c !== ",") { err("cần ',' hoặc '}'"); }
            }
        }
        function arr() {
            var a = [], c;
            i++;
            ws();
            if (text.charAt(i) === "]") { i++; return a; }
            while (true) {
                a.push(value());
                ws();
                c = text.charAt(i++);
                if (c === "]") { return a; }
                if (c !== ",") { err("cần ',' hoặc ']'"); }
            }
        }
        var c, result = value();
        ws();
        if (i !== text.length) { err("dư ký tự"); }
        return result;
    }

    function quote(s) {
        var out = "\"", c, code, k;
        for (k = 0; k < s.length; k++) {
            c = s.charAt(k);
            code = s.charCodeAt(k);
            if (c === "\"" || c === "\\") { out += "\\" + c; }
            else if (c === "\n") { out += "\\n"; }
            else if (c === "\r") { out += "\\r"; }
            else if (c === "\t") { out += "\\t"; }
            else if (code < 0x20) { out += "\\u" + ("0000" + code.toString(16)).slice(-4); }
            else { out += c; }
        }
        return out + "\"";
    }

    function stringify(v) {
        var parts, k;
        if (v === null || v === undefined) { return "null"; }
        if (typeof v === "boolean") { return v ? "true" : "false"; }
        if (typeof v === "number") { return isFinite(v) ? String(v) : "null"; }
        if (typeof v === "string") { return quote(v); }
        if (v instanceof Array) {
            parts = [];
            for (k = 0; k < v.length; k++) { parts.push(stringify(v[k])); }
            return "[" + parts.join(",") + "]";
        }
        parts = [];
        for (k in v) {
            if (v.hasOwnProperty(k)) { parts.push(quote(k) + ":" + stringify(v[k])); }
        }
        return "{" + parts.join(",") + "}";
    }

    return { parse: parse, stringify: stringify };
}());
