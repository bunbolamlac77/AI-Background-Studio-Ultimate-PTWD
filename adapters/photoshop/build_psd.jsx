// build_psd.jsx — dựng PSD/PSB nhiều layer từ TIFF (S00-06).
// arguments[0] = params.json (UTF-8):
// {nonce, status, bg, layers:[{name,file,blend,visible,opacity,mask?}] (dưới→trên),
//  psd_out, flatten_out?, psb_out?}
// Quy tắc: RULES.md mục 3 — không eval, không clipboard (layer chuyển bằng ArtLayer.duplicate giữa document),
// chỉ document do script mở, đóng không lưu, status.json đúng nonce, không ghi đè file đích.
#target photoshop
#include "lib/json_es3.jsx"

(function (scriptArgs) {
    var params = null;
    var status = { nonce: "", ok: false, code: "unknown", message: "", steps: [] };
    var ownDocs = [];
    var origDialogs = app.displayDialogs;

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

    function docList() {
        var a = [];
        for (var i = 0; i < app.documents.length; i++) { a.push(app.documents[i]); }
        return a;
    }

    // Mở TIFF bằng ActionManager (app.open() hạ TIFF16 xuống 8-bit trên máy này — S00-02).
    function openTiff(path) {
        var before = docList();
        var d = new ActionDescriptor();
        d.putPath(charIDToTypeID("null"), new File(path));
        d.putObject(charIDToTypeID("As  "), charIDToTypeID("TIFF"), new ActionDescriptor());
        executeAction(charIDToTypeID("Opn "), d, DialogModes.NO);
        var now = docList();
        for (var i = 0; i < now.length; i++) {
            var seen = false;
            for (var j = 0; j < before.length; j++) { if (now[i] === before[j]) { seen = true; } }
            if (!seen) { ownDocs.push(now[i]); return now[i]; }
        }
        fail("open_failed", "Không nhận được document vừa mở: " + path);
    }

    function closeDoc(d) {
        for (var i = 0; i < ownDocs.length; i++) { if (ownDocs[i] === d) { ownDocs.splice(i, 1); break; } }
        try { d.close(SaveOptions.DONOTSAVECHANGES); } catch (e) {}
    }

    function blendOf(name) {
        var m = {
            normal: BlendMode.NORMAL, multiply: BlendMode.MULTIPLY,
            lineardodge: BlendMode.LINEARDODGE, linearlight: BlendMode.LINEARLIGHT
        };
        if (!m.hasOwnProperty(name)) { fail("bad_blend", "Blend không hỗ trợ: " + name); }
        return m[name];
    }

    function addMaskFromSelection() {
        var d = new ActionDescriptor();
        d.putClass(charIDToTypeID("Nw  "), charIDToTypeID("Chnl"));
        var r = new ActionReference();
        r.putEnumerated(charIDToTypeID("Chnl"), charIDToTypeID("Chnl"), charIDToTypeID("Msk "));
        d.putReference(charIDToTypeID("At  "), r);
        d.putEnumerated(charIDToTypeID("Usng"), charIDToTypeID("UsrM"), charIDToTypeID("RvlS"));
        executeAction(charIDToTypeID("Mk  "), d, DialogModes.NO);
    }

    function addLayer(doc, spec) {
        var src = openTiff(spec.file);
        if (src.bitsPerChannel !== doc.bitsPerChannel) { fail("bit_mismatch", "Layer " + spec.name + " khác độ sâu bit"); }
        var lyr = src.artLayers[0].duplicate(doc, ElementPlacement.PLACEATBEGINNING);
        closeDoc(src);
        app.activeDocument = doc; // document của chính script (xem get_mask.jsx)
        lyr.name = spec.name;
        lyr.blendMode = blendOf(spec.blend);
        lyr.opacity = spec.opacity === undefined ? 100 : spec.opacity;
        if (spec.mask) {
            var m = openTiff(spec.mask);
            var ch = m.channels[0].duplicate(doc);
            closeDoc(m);
            app.activeDocument = doc;
            doc.activeLayer = lyr;
            doc.selection.load(ch, SelectionType.REPLACE);
            addMaskFromSelection();
            doc.selection.deselect();
            ch.remove();
        }
        lyr.visible = spec.visible !== false;
        return lyr;
    }

    function tmpFor(finalPath, ext) {
        var f = new File(finalPath);
        if (f.exists) { fail("output_exists", "File đích đã tồn tại, không ghi đè: " + f.fsName); }
        return { dest: f, tmp: new File(f.parent.fsName + "/.tmp_" + params.nonce + "." + ext) };
    }

    function finish(t) {
        if (!t.tmp.exists) { fail("save_failed", "Không thấy file tạm sau khi lưu"); }
        if (!t.tmp.rename(t.dest.name)) { fail("save_failed", "Đổi tên file tạm thất bại"); }
        return t.dest.length;
    }

    try {
        params = JSONES3.parse(readText(scriptArgs[0]));
        status.nonce = params.nonce;
        app.displayDialogs = DialogModes.NO;

        var doc = openTiff(params.bg);
        app.activeDocument = doc;
        status.bits = String(doc.bitsPerChannel);
        try { status.profile = doc.colorProfileName; } catch (ep) {}
        var bgl = doc.artLayers[0];
        if (bgl.isBackgroundLayer) { bgl.isBackgroundLayer = false; }
        bgl.name = params.bg_name || "Nền";
        for (var i = 0; i < params.layers.length; i++) {
            status.steps.push("layer:" + params.layers[i].name);
            addLayer(doc, params.layers[i]);
        }
        status.layer_count = doc.artLayers.length;

        if (params.flatten_out) {
            status.steps.push("flatten");
            var tf = tmpFor(params.flatten_out, "tif");
            var to = new TiffSaveOptions();
            to.imageCompression = TIFFEncoding.TIFFZIP;
            to.byteOrder = ByteOrder.MACOS;
            to.layers = false;
            to.alphaChannels = false;
            to.embedColorProfile = true;
            doc.saveAs(tf.tmp, to, true, Extension.LOWERCASE);
            status.flatten_bytes = finish(tf);
        }
        if (params.psd_out) {
            status.steps.push("psd");
            var tp = tmpFor(params.psd_out, "psd");
            var po = new PhotoshopSaveOptions();
            po.layers = true;
            po.embedColorProfile = true;
            po.maximizeCompatibility = true;
            doc.saveAs(tp.tmp, po, true, Extension.LOWERCASE);
            status.psd_bytes = finish(tp);
        }
        if (params.psb_out) {
            status.steps.push("psb");
            var tb = tmpFor(params.psb_out, "psb");
            var sd = new ActionDescriptor(), fd = new ActionDescriptor();
            fd.putBoolean(stringIDToTypeID("maximizeCompatibility"), true);
            sd.putObject(charIDToTypeID("As  "), stringIDToTypeID("largeDocumentFormat"), fd);
            sd.putPath(charIDToTypeID("In  "), tb.tmp);
            sd.putBoolean(charIDToTypeID("LwCs"), true);
            sd.putBoolean(charIDToTypeID("Cpy "), true);
            executeAction(charIDToTypeID("save"), sd, DialogModes.NO);
            status.psb_bytes = finish(tb);
        }
        if (params.reopen) {
            status.steps.push("reopen");
            status.reopen = {};
            var rk = ["psd_out", "psb_out"];
            for (var k = 0; k < rk.length; k++) {
                if (!params[rk[k]]) { continue; }
                var rd = app.open(new File(params[rk[k]]));
                ownDocs.push(rd);
                var names = [];
                for (var n = 0; n < rd.artLayers.length; n++) { names.push(rd.artLayers[n].name); }
                var prof = "";
                try { prof = rd.colorProfileName; } catch (er) {}
                status.reopen[rk[k]] = { bits: String(rd.bitsPerChannel), layers: names, profile: prof,
                    width: rd.width.as("px"), height: rd.height.as("px") };
                closeDoc(rd);
            }
        }
        status.ok = true;
        status.code = "ok";
        status.message = "Xong";
    } catch (err) {
        status.ok = false;
        status.code = err.code || "jsx_error";
        status.message = String(err.message || err) + (err.line ? " (dòng " + err.line + ")" : "");
    } finally {
        for (var j = ownDocs.length - 1; j >= 0; j--) {
            try { ownDocs[j].close(SaveOptions.DONOTSAVECHANGES); } catch (e1) {}
        }
        app.displayDialogs = origDialogs;
        writeStatus();
    }
    return status.code;
}(arguments));
