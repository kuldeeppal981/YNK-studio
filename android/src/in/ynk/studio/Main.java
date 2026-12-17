package in.ynk.studio;
import android.app.Activity;
import android.content.*;
import android.media.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.speech.tts.*;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.*;
import java.io.*;
import java.net.*;
import java.util.Locale;

public class Main extends Activity {
  WebView web; TextToSpeech tts; volatile boolean ttsReady; ValueCallback<Uri[]> picker;
  OutputStream out; Uri saved;

  public void onCreate(Bundle b) {
    super.onCreate(b);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    tts = new TextToSpeech(this, new TextToSpeech.OnInitListener() {
      public void onInit(int s) { ttsReady = s == TextToSpeech.SUCCESS; }
    });
    tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
      public void onStart(String id) {}
      public void onDone(String id) { sendVoice(); }
      public void onError(String id) { js("window.onTts('')"); }
    });
    web = new WebView(this);
    WebSettings s = web.getSettings();
    s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
    try { WebSettings.class.getMethod("setForceDark", int.class).invoke(s, 0); } catch (Exception e) { }
    s.setMediaPlaybackRequiresUserGesture(false);
    web.addJavascriptInterface(new Bridge(), "App");
    web.setWebChromeClient(new WebChromeClient() {
      public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
        if (picker != null) picker.onReceiveValue(null);
        picker = cb;
        Intent i = new Intent(Intent.ACTION_GET_CONTENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        String[] t = p.getAcceptTypes();
        if (t.length > 1) { i.setType("*/*"); i.putExtra(Intent.EXTRA_MIME_TYPES, t); }
        else i.setType(t.length > 0 && t[0].length() > 0 ? t[0] : "*/*");
        i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
        try { startActivityForResult(i, 1); } catch (ActivityNotFoundException e) { picker = null; return false; }
        return true;
      }
    });
    setContentView(web);
    File[] old = getCacheDir().listFiles();
    if (old != null) for (File f : old) if (f.getName().startsWith("dl") || f.getName().startsWith("pk")) f.delete();
    web.setWebViewClient(new WebViewClient() {
      public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
        Uri u = r.getUrl();
        if (!"app.ynk".equals(u.getHost())) return null;
        try {
          String p = u.getPath();
          if (p.equals("/index.html")) return new WebResourceResponse("text/html", "utf-8", getAssets().open("index.html"));
          String name = u.getLastPathSegment();
          if (p.equals("/pro.js") || p.equals("/ui.js") || p.equals("/mp4.js") || p.equals("/projects.js") || p.equals("/vosk.js")) return new WebResourceResponse("text/javascript", "utf-8", getAssets().open(name));
          if (p.equals("/model.tar.gz")) return new WebResourceResponse("application/gzip", null, getAssets().open("model.bin"));
          if (p.startsWith("/demo/") && name.matches("[a-z0-9_]+\\.jpg")) return new WebResourceResponse("image/jpeg", null, getAssets().open("demo/" + name));
          if (p.startsWith("/fonts/") && name.matches("[a-z0-9-]+\\.woff2")) return new WebResourceResponse("font/woff2", null, getAssets().open("fonts/" + name));
          if (p.startsWith("/pick/") && name.matches("pk[0-9]+-[0-9]+")) return new WebResourceResponse("application/octet-stream", null, new FileInputStream(new File(getCacheDir(), name)));
          if (p.startsWith("/dl/") && name.matches("dl[0-9]+\\.mp4")) return new WebResourceResponse("video/mp4", null, new FileInputStream(new File(getCacheDir(), name)));
        } catch (IOException e) {}
        return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", new java.util.HashMap<String, String>(), new ByteArrayInputStream(new byte[0]));
      }
      public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return true; }
    });
    web.loadUrl("https://app.ynk/index.html");
  }

  protected void onActivityResult(int req, int res, Intent d) {
    if (req != 1 || picker == null) return;
    Uri[] r = null;
    if (res == RESULT_OK && d != null) {
      ClipData c = d.getClipData();
      if (c != null) { r = new Uri[c.getItemCount()]; for (int i = 0; i < r.length; i++) r[i] = c.getItemAt(i).getUri(); }
      else if (d.getData() != null) r = new Uri[]{d.getData()};
    }
    picker.onReceiveValue(null); picker = null;
    if (r != null) importFiles(r);
  }

  int picks;

  void importFiles(final Uri[] uris) {
    js("window.onPicking(" + uris.length + ")");
    new Thread() { public void run() {
      org.json.JSONArray list = new org.json.JSONArray();
      for (Uri u : uris) {
        try {
          org.json.JSONObject o = new org.json.JSONObject();
          String name = null;
          long time = 0;
          try {
            android.database.Cursor c = getContentResolver().query(u, null, null, null, null);
            if (c != null && c.moveToFirst()) {
              int n = c.getColumnIndex("_display_name"), m = c.getColumnIndex("last_modified"), s = c.getColumnIndex("date_modified");
              if (n >= 0) name = c.getString(n);
              if (m >= 0) time = c.getLong(m); else if (s >= 0) time = c.getLong(s) * 1000;
            }
            if (c != null) c.close();
          } catch (Exception e) {}
          String type = getContentResolver().getType(u);
          String key = "pk" + (++picks) + "-" + System.currentTimeMillis();
          Main.copy(getContentResolver().openInputStream(u), new FileOutputStream(new File(getCacheDir(), key)));
          o.put("url", "pick/" + key); o.put("name", name == null ? key : name); o.put("type", type == null ? "" : type); o.put("time", time);
          list.put(o);
        } catch (Exception e) {}
      }
      js("window.onPicked(" + list.toString() + "," + uris.length + ")");
    } }.start();
  }

  public void onBackPressed() {
    web.evaluateJavascript("window.goBack&&window.goBack()", new ValueCallback<String>() {
      public void onReceiveValue(String v) { if (!"true".equals(v)) finish(); }
    });
  }

  protected void onDestroy() { if (tts != null) tts.shutdown(); super.onDestroy(); }

  void js(final String code) {
    runOnUiThread(new Runnable() { public void run() { web.evaluateJavascript(code, null); } });
  }

  File voiceFile() { return new File(getCacheDir(), "voice.wav"); }

  void sendVoice() {
    try {
      File f = voiceFile();
      byte[] data = new byte[(int) f.length()];
      DataInputStream in = new DataInputStream(new FileInputStream(f));
      in.readFully(data); in.close();
      js("window.onTts('" + Base64.encodeToString(data, Base64.NO_WRAP) + "')");
    } catch (IOException e) { js("window.onTts('')"); }
  }

  static boolean allowed(String url) {
    Uri u = Uri.parse(url);
    String h = u.getHost();
    return "https".equals(u.getScheme()) && h != null && (h.equals("generativelanguage.googleapis.com") || h.equals("pixabay.com") || h.endsWith(".pixabay.com"));
  }

  static void copy(InputStream in, OutputStream o) throws IOException {
    byte[] buf = new byte[65536];
    for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
    in.close();
    o.close();
  }

  void reply(int id, int status, String body) {
    js("window.onNet(" + id + "," + status + "," + org.json.JSONObject.quote(body) + ")");
  }

  Uri videoUri(String id) {
    return Uri.withAppendedPath(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, String.valueOf(Long.parseLong(id)));
  }

  void send(Intent i) {
    i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
    try { startActivity(i); } catch (ActivityNotFoundException e) {}
  }

  class Bridge {
    @JavascriptInterface public String history() {
      org.json.JSONArray list = new org.json.JSONArray();
      try {
        android.database.Cursor c = getContentResolver().query(MediaStore.Video.Media.EXTERNAL_CONTENT_URI,
            new String[]{"_id", "_display_name", "date_added"}, "relative_path LIKE ? AND _display_name LIKE ?",
            new String[]{"Movies/YNK%", "ynk%"}, "date_added DESC");
        while (c != null && c.moveToNext()) {
          org.json.JSONObject o = new org.json.JSONObject();
          o.put("id", c.getString(0)); o.put("name", c.getString(1)); o.put("date", c.getLong(2));
          list.put(o);
        }
        if (c != null) c.close();
      } catch (Exception e) {}
      return list.toString();
    }
    @JavascriptInterface public void viewVideo(String id) {
      send(new Intent(Intent.ACTION_VIEW).setDataAndType(videoUri(id), "video/*"));
    }
    @JavascriptInterface public void shareVideo(String id) {
      Intent i = new Intent(Intent.ACTION_SEND).setType("video/*").putExtra(Intent.EXTRA_STREAM, videoUri(id));
      i.setClipData(ClipData.newRawUri("video", videoUri(id)));
      send(Intent.createChooser(i, "Share video").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
    }
    @JavascriptInterface public void deleteVideo(String id) {
      try { getContentResolver().delete(videoUri(id), null, null); } catch (Exception e) {}
    }
    @JavascriptInterface public boolean openFlow() {
      try {
        startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://labs.google/fx/tools/flow")));
        return true;
      } catch (ActivityNotFoundException e) { return false; }
    }
    @JavascriptInterface public void http(final int id, final String url, final String key, final String body) {
      new Thread() { public void run() {
        try {
          if (!allowed(url)) { reply(id, 0, ""); return; }
          HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
          c.setConnectTimeout(20000); c.setReadTimeout(120000);
          if (key.length() > 0) c.setRequestProperty("x-goog-api-key", key);
          if (body.length() > 0) {
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            OutputStream o = c.getOutputStream(); o.write(body.getBytes("UTF-8")); o.close();
          }
          int status = c.getResponseCode();
          InputStream in = status < 400 ? c.getInputStream() : c.getErrorStream();
          ByteArrayOutputStream all = new ByteArrayOutputStream();
          if (in != null) Main.copy(in, all);
          reply(id, status, all.toString("UTF-8"));
        } catch (Exception e) { reply(id, 0, ""); }
      } }.start();
    }
    @JavascriptInterface public void download(final int id, final String url) {
      new Thread() { public void run() {
        try {
          if (!allowed(url)) { reply(id, 0, ""); return; }
          HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
          c.setConnectTimeout(20000); c.setReadTimeout(120000);
          int status = c.getResponseCode();
          if (status != 200) { reply(id, status, ""); return; }
          String name = "dl" + id + ".mp4";
          Main.copy(c.getInputStream(), new FileOutputStream(new File(getCacheDir(), name)));
          reply(id, 200, name);
        } catch (Exception e) { reply(id, 0, ""); }
      } }.start();
    }
    @JavascriptInterface public String asset(String name) {
      if (!"outro.mp4".equals(name)) return "";
      try {
        InputStream in = getAssets().open(name);
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        for (int n; (n = in.read(buf)) > 0; ) all.write(buf, 0, n);
        in.close();
        return Base64.encodeToString(all.toByteArray(), Base64.NO_WRAP);
      } catch (IOException e) { return ""; }
    }
    @JavascriptInterface public boolean copy(String text) {
      try {
        ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("prompt", text));
        return true;
      } catch (Exception e) { return false; }
    }
    @JavascriptInterface public void tts(String text, String code, float rate, float pitch) {
      int lang = ttsReady ? tts.setLanguage(new Locale("en".equals(code) ? "en" : "hi", "IN")) : TextToSpeech.LANG_NOT_SUPPORTED;
      if (lang < TextToSpeech.LANG_AVAILABLE || text.length() > TextToSpeech.getMaxSpeechInputLength()) { js("window.onTts('')"); return; }
      tts.setSpeechRate(rate);
      tts.setPitch(pitch);
      if (tts.synthesizeToFile(text, new Bundle(), voiceFile(), "v") != TextToSpeech.SUCCESS) js("window.onTts('')");
    }
    @JavascriptInterface public boolean begin(String name, String mime) {
      try {
        ContentValues v = new ContentValues();
        boolean image = mime.startsWith("image/");
        v.put("_display_name", name); v.put("mime_type", mime); v.put("relative_path", image ? "Pictures/YNK" : "Movies/YNK");
        saved = getContentResolver().insert(image ? MediaStore.Images.Media.EXTERNAL_CONTENT_URI : MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v);
        out = getContentResolver().openOutputStream(saved);
        return out != null;
      } catch (Exception e) { return false; }
    }
    @JavascriptInterface public boolean chunk(String b64) {
      try { out.write(Base64.decode(b64, Base64.DEFAULT)); return true; } catch (Exception e) { return false; }
    }
    // Length of the saved video as the phone itself reads it, in milliseconds (-1 if unknown).
    @JavascriptInterface public int duration() {
      MediaMetadataRetriever r = new MediaMetadataRetriever();
      try {
        r.setDataSource(Main.this, saved);
        String d = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
        return d == null ? -1 : Integer.parseInt(d);
      } catch (Throwable e) { return -1; }
      finally { try { r.release(); } catch (Throwable e) {} }
    }
    // Rewrites the saved video as a normal MP4 with the full length. The old file is replaced only if the new one is longer.
    @JavascriptInterface public boolean remux() {
      File tmp = new File(getCacheDir(), "remux.mp4");
      MediaExtractor ex = new MediaExtractor();
      MediaMuxer mux = null; boolean started = false;
      try {
        tmp.delete();
        ex.setDataSource(Main.this, saved, null);
        mux = new MediaMuxer(tmp.getAbsolutePath(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        int n = ex.getTrackCount(); int[] map = new int[n];
        for (int i = 0; i < n; i++) {
          MediaFormat f = ex.getTrackFormat(i); String m = f.getString(MediaFormat.KEY_MIME);
          if (m != null && (m.startsWith("video/") || m.startsWith("audio/"))) { map[i] = mux.addTrack(f); ex.selectTrack(i); } else map[i] = -1;
        }
        mux.start(); started = true;
        java.nio.ByteBuffer buf = java.nio.ByteBuffer.allocate(4 * 1024 * 1024);
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        while (true) {
          buf.clear();
          int size = ex.readSampleData(buf, 0);
          if (size < 0) break;
          int t = ex.getSampleTrackIndex();
          if (t >= 0 && map[t] >= 0) {
            info.set(0, size, ex.getSampleTime(), (ex.getSampleFlags() & MediaExtractor.SAMPLE_FLAG_SYNC) != 0 ? 1 : 0);
            mux.writeSampleData(map[t], buf, info);
          }
          ex.advance();
        }
        mux.stop(); started = false; mux.release(); mux = null; ex.release();
        MediaMetadataRetriever r = new MediaMetadataRetriever(); int newMs = -1;
        try { r.setDataSource(tmp.getAbsolutePath()); String d = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION); if (d != null) newMs = Integer.parseInt(d); } finally { r.release(); }
        if (newMs <= duration()) { tmp.delete(); return false; }
        OutputStream o = getContentResolver().openOutputStream(saved, "wt");
        Main.copy(new FileInputStream(tmp), o);
        tmp.delete();
        return true;
      } catch (Throwable e) {
        try { if (mux != null) { if (started) mux.stop(); mux.release(); } } catch (Throwable x) {}
        try { ex.release(); } catch (Throwable x) {}
        tmp.delete();
        return false;
      }
    }
    @JavascriptInterface public boolean end(boolean ok) {
      try {
        if (out != null) out.close();
        out = null;
        if (!ok && saved != null) getContentResolver().delete(saved, null, null);
        return true;
      } catch (Exception e) { return false; }
    }
  }
}
