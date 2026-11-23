// get_mask.jsx — P4: Select Subject (chế độ Device) → mask TIFF xám 16-bit (S00-02).
// Gọi qua runner.applescript; arguments[0] = đường dẫn params.json (UTF-8):
// {nonce, mode: "mask"|"roundtrip", input, output, status, cancel_flag?, expected_w?, expected_h?, debug_sleep_s?}
// Quy tắc: RULES.md mục 3 — không eval, không clipboard, chỉ document do script mở (INV-15),
// đóng không lưu, trả lại preference, status.json ghi qua file tạm + rename, đúng nonce.
#target photoshop
#include "lib/json_es3.jsx"

(function (scriptArgs) {
    var params = null;
    var status = { nonce: "", ok: false, code: "unknown", message: "", steps: [] };
    var ownDocs = [];
    var origDialogs = app.displayDialogs;
    var origMode = null;
    var SUBJ_KEY = stringIDToTypeID("imageProcessingSelectSubjectPrefs");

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

    function step(name) {
        status.steps.push(name);
        if (params.cancel_flag && new File(params.cancel_flag).exists) {
            fail("cancelled", "Đã huỷ theo yêu cầu (trước bước " + name + ")");
        }
    }

    function appRef(prop) {
        var r = new ActionReference();
        if (prop) { r.putProperty(stringIDToTypeID("property"), stringIDToTypeID(prop)); }
        r.putEnumerated(charIDToTypeID("capp"), charIDToTypeID("Ordn"), charIDToTypeID("Trgt"));
        return r;
    }

    function getSubjectMode() {
        var p = executeActionGet(appRef("imageProcessingPrefs"))
            .getObjectValue(stringIDToTypeID("imageProcessingPrefs"));
        return typeIDToStringID(p.getEnumerationValue(SUBJ_KEY));
    }

    function setSubjectMode(modeStr) {
        var d = new ActionDescriptor(), v = new ActionDescriptor();
        d.putReference(stringIDToTypeID("null"), appRef("imageProcessingPrefs"));
        v.putEnumerated(SUBJ_KEY, SUBJ_KEY, stringIDToTypeID(modeStr));
        d.putObject(stringIDToTypeID("to"), stringIDToTypeID("imageProcessingPrefs"), v);
        executeAction(stringIDToTypeID("set"), d, DialogModes.NO);
    }

    function docList() {
        var a = [];
        for (var i = 0; i < app.documents.length; i++) { a.push(app.documents[i]); }
        return a;
    }

    // Mở TIFF bằng ActionManager ép định dạng TIFF: app.open() trên máy này (PS 28.0.0) hạ TIFF16
    // xuống 8-bit (S00-02). Nhận document mới bằng so danh sách trước/sau, không đọc activeDocument.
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
        opts.embedColorProfile = params.mode === "roundtrip";
        try {
            doc.saveAs(tmp, opts, true, Extension.LOWERCASE);
        } catch (e) {
            fail("save_failed", "Photoshop lưu TIFF thất bại: " + e.message);
        }
        if (!tmp.exists) { fail("save_failed", "Không thấy file tạm sau khi lưu"); }
        if (!tmp.rename(finalFile.name)) { fail("save_failed", "Đổi tên file tạm thất bại"); }
    }

    try {
        params = JSONES3.parse(readText(scriptArgs[0]));
        status.nonce = params.nonce;
        app.displayDialogs = DialogModes.NO;

        step("open");
        var doc = openTiff16(params.input);
        ownDocs.push(doc);
        app.activeDocument = doc; // gán document của chính script, không đọc document người dùng
        status.width = doc.width.as("px");
        status.height = doc.height.as("px");
        status.bits = String(doc.bitsPerChannel);
        if (doc.bitsPerChannel !== BitsPerChannelType.SIXTEEN) {
            fail("bit_depth", "Photoshop mở ảnh không ở 16-bit (" + status.bits + ") — dừng, không hạ bit (INV-08)");
        }
        if (params.expected_w && (status.width !== params.expected_w || status.height !== params.expected_h)) {
            fail("size_mismatch", "Kích thước mở ra lệch: " + status.width + "x" + status.height);
        }

        if (params.mode === "roundtrip") {
            step("save");
            saveTiffAtomic(doc, params.output);
        } else {
            step("device_mode");
            origMode = getSubjectMode();
            status.subject_mode_before = origMode;
            if (origMode !== "imageProcessingModeDevice") { setSubjectMode("imageProcessingModeDevice"); }
            status.subject_mode_used = getSubjectMode();
            if (status.subject_mode_used !== "imageProcessingModeDevice") {
                fail("cloud_mode", "Photoshop đang đặt xử lý trên đám mây — đổi sang Thiết bị");
            }
            if (params.debug_sleep_s) {
                step("debug_sleep");
                $.sleep(params.debug_sleep_s * 1000);
            }

            step("select_subject");
            var sd = new ActionDescriptor();
            sd.putBoolean(stringIDToTypeID("sampleAllLayers"), false);
            executeAction(stringIDToTypeID("autoCutout"), sd, DialogModes.NO);
            try {
                doc.selection.bounds;
            } catch (e) {
                fail("no_subject", "Select Subject không chọn được vùng nào");
            }

            step("split_channels");
            var ch = doc.channels.add();
            doc.selection.store(ch, SelectionType.REPLACE);
            doc.selection.deselect();
            var parts = doc.splitChannels(); // đóng doc gốc, mở các document xám mới
            ownDocs = [];
            for (var i = 0; i < parts.length; i++) { ownDocs.push(parts[i]); }
            var maskDoc = parts[parts.length - 1];
            status.mask_bits = String(maskDoc.bitsPerChannel);

            step("save");
            saveTiffAtomic(maskDoc, params.output);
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
