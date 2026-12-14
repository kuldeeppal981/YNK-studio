package in.ynk.studio;
import android.app.Activity;
import android.content.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.speech.tts.*;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.*;
import java.io.*;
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
    web.loadUrl("file:///android_asset/index.html");
  }

  protected void onActivityResult(int req, int res, Intent d) {
    if (req != 1 || picker == null) return;
    Uri[] r = null;
    if (res == RESULT_OK && d != null) {
      ClipData c = d.getClipData();
      if (c != null) { r = new Uri[c.getItemCount()]; for (int i = 0; i < r.length; i++) r[i] = c.getItemAt(i).getUri(); }
      else if (d.getData() != null) r = new Uri[]{d.getData()};
    }
    picker.onReceiveValue(r); picker = null;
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

  class Bridge {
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
    @JavascriptInterface public void tts(String text) {
      int lang = ttsReady ? tts.setLanguage(new Locale("hi", "IN")) : TextToSpeech.LANG_NOT_SUPPORTED;
      if (lang < TextToSpeech.LANG_AVAILABLE || text.length() > TextToSpeech.getMaxSpeechInputLength()) { js("window.onTts('')"); return; }
      tts.setSpeechRate(1.05f);
      if (tts.synthesizeToFile(text, new Bundle(), voiceFile(), "v") != TextToSpeech.SUCCESS) js("window.onTts('')");
    }
    @JavascriptInterface public boolean begin(String name, String mime) {
      try {
        ContentValues v = new ContentValues();
        v.put("_display_name", name); v.put("mime_type", mime); v.put("relative_path", "Movies/YNK");
        saved = getContentResolver().insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v);
        out = getContentResolver().openOutputStream(saved);
        return out != null;
      } catch (Exception e) { return false; }
    }
    @JavascriptInterface public boolean chunk(String b64) {
      try { out.write(Base64.decode(b64, Base64.DEFAULT)); return true; } catch (Exception e) { return false; }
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
