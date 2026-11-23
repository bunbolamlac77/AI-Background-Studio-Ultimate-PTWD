// s00_03_refine_hair.jsx — PoC S00-03: Refine Hair / Select and Mask gọi được qua script không?
// Gọi qua adapters/photoshop/runner.applescript; arguments[0] = params.json (UTF-8):
// {nonce, input, out_dir, status, expected_w?, expected_h?,
//  variants: [{name, kind?: "refine_edge", radius, smart, deep, contrast?}], events?: [stringID|"c:xxxx"]}
// - "base": Select Subject chế độ Device (như get_mask.jsx).
// - variants: smartBrushWorkspace (Select and Mask không giao diện), output = Selection.
// - events: thử executeAction(stringID) với DialogModes.NO, ghi lỗi; thành công → lưu mask.
// Mỗi kết quả lưu vào channel riêng → splitChannels → TIFF xám 16-bit <out_dir>/<name>.tif.
// Quy tắc như get_mask.jsx: không eval, không clipboard, không đọc activeDocument, đóng không lưu.
#target photoshop
#include "../adapters/photoshop/lib/json_es3.jsx"

(function (scriptArgs) {
    var params = null;
    var status = { nonce: "", ok: false, code: "unknown", message: "", steps: [], results: {} };
    var ownDocs = [];
    var origDialogs = app.displayDialogs;
    var origMode = null;
    var SUBJ_KEY = stringIDToTypeID("imageProcessingSelectSubjectPrefs");
    function s(id) { return stringIDToTypeID(id); }

    function readText(path) {
        var f = new File(path);
        f.encoding = "UTF-8";
        if (!f.open("r")) { throw new Error("Không mở được " + path); }
        var t = f.read();
        f.close();
        return t;
    }

    function writeStatus() {
        if (!params || !params.status) { return; }
        var target = new File(params.status);
        var tmp = new File(params.status + ".tmp");
        tmp.encoding = "UTF-8";
        if (!tmp.open("w")) { return; }
        tmp.write(JSONES3.stringify(status));
        tmp.close();
        if (target.exists) { target.remove(); }
        tmp.rename(target.name);
    }

    function fail(code, message) {
        var e = new Error(message);
        e.code = code;
        throw e;
    }

    function appRef(prop) {
        var r = new ActionReference();
        if (prop) { r.putProperty(s("property"), s(prop)); }
        r.putEnumerated(charIDToTypeID("capp"), charIDToTypeID("Ordn"), charIDToTypeID("Trgt"));
        return r;
    }

    function getSubjectMode() {
        var p = executeActionGet(appRef("imageProcessingPrefs")).getObjectValue(s("imageProcessingPrefs"));
        return typeIDToStringID(p.getEnumerationValue(SUBJ_KEY));
    }

    function setSubjectMode(modeStr) {
        var d = new ActionDescriptor(), v = new ActionDescriptor();
        d.putReference(s("null"), appRef("imageProcessingPrefs"));
        v.putEnumerated(SUBJ_KEY, SUBJ_KEY, s(modeStr));
        d.putObject(s("to"), s("imageProcessingPrefs"), v);
        executeAction(s("set"), d, DialogModes.NO);
    }

    function docList() {
        var a = [];
        for (var i = 0; i < app.documents.length; i++) { a.push(app.documents[i]); }
        return a;
    }

    function openTiff16(path) {
        var before = docList();
        var d = new ActionDescriptor();
        d.putPath(charIDToTypeID("null"), new File(path));
        d.putObject(charIDToTypeID("As  "), charIDToTypeID("TIFF"), new ActionDescriptor());
        executeAction(charIDToTypeID("Opn "), d, DialogModes.NO);
        var now = docList();
        for (var i = 0; i < now.length; i++) {
            var seen = false;
            for (var j = 0; j < before.length; j++) { if (now[i] === before[j]) { seen = true; } }
            if (!seen) { return now[i]; }
        }
        fail("open_failed", "Không nhận được document vừa mở");
    }

    function saveTiffAtomic(doc, finalPath) {
        var finalFile = new File(finalPath);
        if (finalFile.exists) { fail("output_exists", "File đích đã tồn tại, không ghi đè: " + finalFile.fsName); }
        var tmp = new File(finalFile.parent.fsName + "/.tmp_" + params.nonce + ".tif");
        var opts = new TiffSaveOptions();
        opts.imageCompression = TIFFEncoding.TIFFZIP;
        opts.byteOrder = ByteOrder.MACOS;
        opts.alphaChannels = false;
        opts.layers = false;
        opts.embedColorProfile = false;
        doc.saveAs(tmp, opts, true, Extension.LOWERCASE);
        if (!tmp.exists || !tmp.rename(finalFile.name)) { fail("save_failed", "Lưu/đổi tên file tạm thất bại"); }
    }

    function selectionEmpty(doc) {
        try { doc.selection.bounds; return false; } catch (e) { return true; }
    }

    function smartBrush(v) {
        var d = new ActionDescriptor();
        d.putUnitDouble(s("smartBrushRadius"), s("pixelsUnit"), v.radius);
        d.putInteger(s("smartBrushSmooth"), 0);
        d.putUnitDouble(s("smartBrushFeather"), s("pixelsUnit"), 0);
        d.putUnitDouble(s("smartBrushContrast"), s("percentUnit"), v.contrast || 0);
        d.putUnitDouble(s("smartBrushShiftEdge"), s("percentUnit"), 0);
        d.putBoolean(s("sampleAllLayers"), false);
        d.putBoolean(s("smartBrushUseSmartRadius"), !!v.smart);
        d.putBoolean(s("smartBrushUseDeepMatte"), !!v.deep);
        d.putBoolean(s("smartBrushDecontaminate"), false);
        d.putUnitDouble(s("smartBrushDeconAmount"), s("percentUnit"), 100);
        d.putEnumerated(s("refineEdgeOutput"), s("refineEdgeOutput"), s("selectionOutputToSelection"));
        executeAction(s("smartBrushWorkspace"), d, DialogModes.NO);
    }

    // Refine Edge kiểu cũ (trước Select and Mask); tham số refineEdge* có trong binary PS 28.
    function refineEdgeLegacy(v) {
        var d = new ActionDescriptor();
        d.putUnitDouble(s("refineEdgeBorderRadius"), s("pixelsUnit"), v.radius);
        d.putUnitDouble(s("refineEdgeBorderContrast"), s("percentUnit"), v.contrast || 0);
        d.putInteger(s("refineEdgeSmooth"), 0);
        d.putUnitDouble(s("refineEdgeFeatherRadius"), s("pixelsUnit"), 0);
        d.putUnitDouble(s("refineEdgeChoke"), s("percentUnit"), 0);
        d.putBoolean(s("refineEdgeAutoRadius"), !!v.smart);
        d.putBoolean(s("refineEdgeDecontaminate"), false);
        d.putEnumerated(s("refineEdgeOutput"), s("refineEdgeOutput"), s("selectionOutputToSelection"));
        executeAction(s("refineSelectionEdge"), d, DialogModes.NO);
    }

    // Chạy fn trên vùng chọn gốc; thành công + vùng chọn không rỗng → lưu channel tên name.
    function attempt(doc, baseCh, name, fn, names) {
        var r = { ok: false };
        var t0 = new Date().getTime();
        status.current = name; // ghi trước lệnh: nếu Photoshop crash, status cho biết lệnh nào
        writeStatus();
        try {
            doc.selection.load(baseCh, SelectionType.REPLACE);
            fn();
            if (selectionEmpty(doc)) {
                r.err = "vùng chọn rỗng sau lệnh";
            } else {
                var ch = doc.channels.add();
                ch.name = name;
                doc.selection.store(ch, SelectionType.REPLACE);
                names.push(name);
                r.ok = true;
            }
        } catch (e) {
            r.err = String(e.message || e);
            r.errno = e.number;
        }
        r.ms = new Date().getTime() - t0;
        status.results[name] = r;
        status.current = "";
        writeStatus();
    }

    try {
        params = JSONES3.parse(readText(scriptArgs[0]));
        status.nonce = params.nonce;
        app.displayDialogs = DialogModes.NO;

        status.steps.push("open");
        var doc = openTiff16(params.input);
        ownDocs.push(doc);
        app.activeDocument = doc; // document của chính script
        status.width = doc.width.as("px");
        status.height = doc.height.as("px");
        if (doc.bitsPerChannel !== BitsPerChannelType.SIXTEEN) {
            fail("bit_depth", "Photoshop mở ảnh không ở 16-bit — dừng (INV-08)");
        }
        if (params.expected_w && (status.width !== params.expected_w || status.height !== params.expected_h)) {
            fail("size_mismatch", "Kích thước mở ra lệch: " + status.width + "x" + status.height);
        }

        status.steps.push("device_mode");
        origMode = getSubjectMode();
        if (origMode !== "imageProcessingModeDevice") { setSubjectMode("imageProcessingModeDevice"); }
        status.subject_mode_used = getSubjectMode();
        if (status.subject_mode_used !== "imageProcessingModeDevice") {
            fail("cloud_mode", "Photoshop đang đặt xử lý trên đám mây — đổi sang Thiết bị");
        }

        status.steps.push("base");
        var t0 = new Date().getTime();
        var sd = new ActionDescriptor();
        sd.putBoolean(s("sampleAllLayers"), false);
        executeAction(s("autoCutout"), sd, DialogModes.NO);
        if (selectionEmpty(doc)) { fail("no_subject", "Select Subject không chọn được vùng nào"); }
        var baseCh = doc.channels.add();
        baseCh.name = "base";
        doc.selection.store(baseCh, SelectionType.REPLACE);
        status.results.base = { ok: true, ms: new Date().getTime() - t0 };
        var names = ["base"];

        var vs = params.variants || [];
        for (var i = 0; i < vs.length; i++) {
            status.steps.push("variant:" + vs[i].name);
            (function (v) {
                attempt(doc, baseCh, v.name, function () {
                    if (v.kind === "refine_edge") { refineEdgeLegacy(v); } else { smartBrush(v); }
                }, names);
            }(vs[i]));
        }
        var evs = params.events || [];
        for (var k = 0; k < evs.length; k++) {
            status.steps.push("event:" + evs[k]);
            (function (id) {
                // "c:xxxx" = charID 4 ký tự, còn lại = stringID
                var isChar = id.indexOf("c:") === 0;
                var tid = isChar ? charIDToTypeID(id.substr(2)) : s(id);
                attempt(doc, baseCh, "ev_" + (isChar ? "c_" + id.substr(2) : id), function () {
                    executeAction(tid, new ActionDescriptor(), DialogModes.NO);
                }, names);
            }(evs[k]));
        }

        status.steps.push("split_save");
        doc.selection.deselect();
        var parts = doc.splitChannels(); // RGB 3 kênh + các alpha theo thứ tự tạo
        ownDocs = [];
        for (var p = 0; p < parts.length; p++) { ownDocs.push(parts[p]); }
        var first = parts.length - names.length;
        if (first < 0) { fail("split_failed", "splitChannels trả thiếu document"); }
        status.saved = [];
        for (var n = 0; n < names.length; n++) {
            saveTiffAtomic(parts[first + n], params.out_dir + "/" + names[n] + ".tif");
            status.saved.push(names[n]);
        }
        status.ok = true;
        status.code = "ok";
        status.message = "Xong";
    } catch (err) {
        status.ok = false;
        status.code = err.code || "jsx_error";
        status.message = String(err.message || err) + (err.line ? " (dòng " + err.line + ")" : "");
    } finally {
        for (var j = 0; j < ownDocs.length; j++) {
            try { ownDocs[j].close(SaveOptions.DONOTSAVECHANGES); } catch (e1) {}
        }
        if (origMode !== null) {
            try {
                if (getSubjectMode() !== origMode) { setSubjectMode(origMode); }
                status.subject_mode_restored = getSubjectMode();
            } catch (e2) {
                status.restore_error = String(e2);
            }
        }
        app.displayDialogs = origDialogs;
        writeStatus();
    }
    return status.code;
}(arguments));
