package ai.olano.app;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Shader;
import android.webkit.CookieManager;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/**
 * The round picture of the agent a notification came from.
 *
 * The push names a path on the person's own deployment ({@code avatar}, see
 * olano/push/events.py); it is fetched with the session cookie, so the picture
 * never passes through Google or Olano Cloud. The last one per agent is kept in
 * the cache directory under the path, which changes with the picture. Without a
 * picture, or when it cannot be fetched, the agent's initial on its own colour,
 * the colour the iOS widgets give it. Android half of NotificationService.swift.
 */
final class AgentPicture {

    private static final int SIZE = 192;
    private static final int MAX_BYTES = 2 * 1024 * 1024;
    private static final int TIMEOUT_MS = 6000;

    private AgentPicture() {}

    /** Never null. {@code origin} is null when the push is not from this deployment. */
    static Bitmap of(Context context, String origin, String path, String sender, String agent) {
        String seed = agent.isEmpty() ? sender : agent;
        // The path is joined to the deployment's address and sent its cookie, so
        // only the avatar route is accepted.
        if (origin != null && path.startsWith("/api/agents/")) {
            try {
                Bitmap picture = load(context, origin + path, seed);
                if (picture != null) return round(picture);
            } catch (Exception | OutOfMemoryError ignored) {
                // The initial, below.
            }
        }
        return initial(sender, seed);
    }

    private static Bitmap load(Context context, String url, String seed) throws Exception {
        File dir = new File(context.getCacheDir(), "agent-pictures");
        String prefix = Integer.toHexString(hash(seed)) + "-";
        File kept = new File(dir, prefix + Integer.toHexString(hash(url)));
        if (kept.isFile()) {
            Bitmap bitmap = BitmapFactory.decodeFile(kept.getPath());
            if (bitmap != null) return bitmap;
        }
        byte[] bytes = fetch(url);
        if (bytes == null) return null;
        Bitmap bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
        if (bitmap == null) return null;
        if (dir.isDirectory() || dir.mkdirs()) {
            File[] old = dir.listFiles((parent, name) -> name.startsWith(prefix));
            if (old != null) for (File file : old) file.delete();
            try (FileOutputStream out = new FileOutputStream(kept)) {
                out.write(bytes);
            }
        }
        return bitmap;
    }

    private static byte[] fetch(String url) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        try {
            connection.setConnectTimeout(TIMEOUT_MS);
            connection.setReadTimeout(TIMEOUT_MS);
            connection.setInstanceFollowRedirects(false);
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null && !cookie.isEmpty()) connection.setRequestProperty("Cookie", cookie);
            if (connection.getResponseCode() != 200) return null;
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            try (InputStream in = connection.getInputStream()) {
                byte[] chunk = new byte[16384];
                int read;
                while ((read = in.read(chunk)) != -1) {
                    out.write(chunk, 0, read);
                    if (out.size() > MAX_BYTES) return null;
                }
            }
            return out.toByteArray();
        } finally {
            connection.disconnect();
        }
    }

    private static Bitmap round(Bitmap source) {
        int side = Math.min(source.getWidth(), source.getHeight());
        float scale = (float) SIZE / side;
        Matrix matrix = new Matrix();
        matrix.setScale(scale, scale);
        matrix.postTranslate((SIZE - source.getWidth() * scale) / 2f, (SIZE - source.getHeight() * scale) / 2f);
        BitmapShader shader = new BitmapShader(source, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
        shader.setLocalMatrix(matrix);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
        paint.setShader(shader);
        Bitmap out = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888);
        new Canvas(out).drawCircle(SIZE / 2f, SIZE / 2f, SIZE / 2f, paint);
        return out;
    }

    private static Bitmap initial(String name, String seed) {
        float hue = Integer.remainderUnsigned(hash(seed), 360);
        Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        paint.setColor(Color.HSVToColor(new float[] { hue, 0.55f, 0.78f }));
        Bitmap out = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(out);
        canvas.drawCircle(SIZE / 2f, SIZE / 2f, SIZE / 2f, paint);
        String letter = name.substring(0, name.offsetByCodePoints(0, 1)).toUpperCase(Locale.ROOT);
        paint.setColor(Color.WHITE);
        paint.setTextSize(SIZE / 2f);
        paint.setTextAlign(Paint.Align.CENTER);
        canvas.drawText(letter, SIZE / 2f, SIZE / 2f - (paint.ascent() + paint.descent()) / 2f, paint);
        return out;
    }

    /** FNV-1a, as in OlanoWidgets/Theme.swift. */
    private static int hash(String text) {
        int hash = 0x811c9dc5;
        for (byte b : text.getBytes(StandardCharsets.UTF_8)) {
            hash ^= b & 0xff;
            hash *= 16777619;
        }
        return hash;
    }
}
