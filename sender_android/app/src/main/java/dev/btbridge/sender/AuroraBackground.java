package dev.btbridge.sender;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.view.View;
import android.view.animation.LinearInterpolator;

/** Black vinyl: a near-black canvas, a faint brass glow and fine grain. The glass panels sit on top. */
public class AuroraBackground extends View {
    private static final int[] COLORS = {0xC8A04A, 0x8A6A2F, 0x3A322A, 0xE2C27D};
    private static final int[] ALPHAS = {0x34, 0x1E, 0x38, 0x14};
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Matrix matrix = new Matrix();
    private final RadialGradient[] shaders = new RadialGradient[COLORS.length];
    private final float[] radii = new float[COLORS.length];
    private Paint veil;
    private final Paint grain = new Paint();
    private ValueAnimator animator;
    private float t = 0.7f;

    public AuroraBackground(Context context) {
        super(context);
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        float base = Math.max(w, h);
        float[] scale = {0.62f, 0.58f, 0.66f, 0.46f};
        for (int i = 0; i < COLORS.length; i++) {
            radii[i] = base * scale[i];
            shaders[i] = new RadialGradient(0, 0, radii[i],
                    new int[]{(ALPHAS[i] << 24) | COLORS[i], COLORS[i]}, null, Shader.TileMode.CLAMP);
        }
        grain.setShader(new BitmapShader(makeGrain(), Shader.TileMode.REPEAT, Shader.TileMode.REPEAT));
        veil = new Paint();
        veil.setShader(new LinearGradient(0, 0, 0, h, new int[]{0x00000000, 0x55000000}, null, Shader.TileMode.CLAMP));
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (!ValueAnimator.areAnimatorsEnabled()) return;           // respect "remove animations"
        animator = ValueAnimator.ofFloat(0f, (float) (2 * Math.PI));
        animator.setDuration(90000);
        animator.setRepeatCount(ValueAnimator.INFINITE);
        animator.setInterpolator(new LinearInterpolator());
        animator.addUpdateListener(a -> {
            t = (float) a.getAnimatedValue();
            invalidate();
        });
        animator.start();
    }

    @Override
    protected void onDetachedFromWindow() {
        if (animator != null) animator.cancel();
        super.onDetachedFromWindow();
    }

    /** 96x96 tile of fine warm-white speckle: the "vinyl" texture. */
    private static Bitmap makeGrain() {
        int n = 96;
        int[] px = new int[n * n];
        java.util.Random r = new java.util.Random(7);
        for (int i = 0; i < px.length; i++) px[i] = (r.nextInt(26) << 24) | 0x00F1E7D3;
        return Bitmap.createBitmap(px, n, n, Bitmap.Config.ARGB_8888);
    }

    /** Pause while the screen is not visible to save battery. */
    public void setRunning(boolean run) {
        if (animator == null) return;
        if (run) animator.resume();
        else animator.pause();
    }

    @Override
    protected void onDraw(Canvas c) {
        int w = getWidth(), h = getHeight();
        c.drawColor(0xFF0C0B0A);
        if (shaders[0] == null) return;
        float s = (float) Math.sin(t), co = (float) Math.cos(t);
        float s2 = (float) Math.sin(t * 2f), c2 = (float) Math.cos(t * 2f);
        blob(c, 0, w * (0.15f + 0.10f * s), h * (0.12f + 0.05f * co));
        blob(c, 1, w * (0.92f + 0.06f * co), h * (0.38f + 0.07f * s2));
        blob(c, 2, w * (0.10f + 0.08f * c2), h * (0.72f + 0.06f * s));
        blob(c, 3, w * (0.78f + 0.08f * s), h * (0.95f + 0.03f * co));
        c.drawRect(0, 0, w, h, veil);
        c.drawRect(0, 0, w, h, grain);
    }

    private void blob(Canvas c, int i, float cx, float cy) {
        matrix.setTranslate(cx, cy);
        shaders[i].setLocalMatrix(matrix);
        paint.setShader(shaders[i]);
        c.drawCircle(cx, cy, radii[i], paint);
    }
}
