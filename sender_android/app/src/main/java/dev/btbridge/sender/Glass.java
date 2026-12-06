package dev.btbridge.sender;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;

/** Drawables for the "liquid glass" look: translucent body, bright diagonal edge, soft top sheen. */
final class Glass {
    static final int ACCENT = 0xFFC8A04A;     // brass
    static final int ACCENT_HI = 0xFFE2C27D;  // polished brass
    static final int ON_ACCENT = 0xFF1A1306;  // dark text/icons on brass
    static final int OK = 0xFF8BC48A;         // pilot-lamp green
    static final int TEXT = 0xFFF1E7D3;       // cream
    static final int MUTED = 0xFFA89A82;      // tan
    static final int AMBER = 0xFFE0A33A;
    static final int RED = 0xFFD9604C;

    private Glass() { }

    static int dp(Context c, float v) {
        return Math.round(v * c.getResources().getDisplayMetrics().density);
    }

    /** A frosted panel. `selected` tints it teal. */
    static Drawable panel(Context c, float radiusDp, boolean selected) {
        int inset = Math.max(1, dp(c, 1));
        float r = dp(c, radiusDp);
        GradientDrawable edge = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                selected ? new int[]{0xDDE2C27D, 0x33C8A04A, 0x99C8A04A}
                         : new int[]{0x66E2C27D, 0x12C8A04A, 0x38C8A04A});
        edge.setCornerRadius(r);
        GradientDrawable body = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                selected ? new int[]{0x33C8A04A, 0x14C8A04A} : new int[]{0x16F1E7D3, 0x07F1E7D3});
        body.setCornerRadius(Math.max(0, r - inset));
        GradientDrawable sheen = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0x18F1E7D3, 0x00F1E7D3, 0x00F1E7D3});
        sheen.setCornerRadius(Math.max(0, r - inset));
        LayerDrawable layers = new LayerDrawable(new Drawable[]{edge, body, sheen});
        layers.setLayerInset(1, inset, inset, inset, inset);
        layers.setLayerInset(2, inset, inset, inset, inset);
        return layers;
    }

    static Drawable oval(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(color);
        return d;
    }

    /** Empty circle outline (unselected check mark). */
    static Drawable ring(Context c) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(Color.TRANSPARENT);
        d.setStroke(Math.max(1, dp(c, 1.5f)), 0x77FFFFFF);
        return d;
    }

    /** The big round start button: a glass sphere when idle, a glowing teal one while streaming. */
    static Drawable orb(Context c, boolean on) {
        int inset = Math.max(2, dp(c, 1.5f));
        GradientDrawable ring = new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{on ? 0xFFE2C27D : 0x99C8A04A, 0x22000000, on ? 0xFF8A6A2F : 0x55C8A04A});
        ring.setShape(GradientDrawable.OVAL);
        GradientDrawable core = new GradientDrawable();
        core.setShape(GradientDrawable.OVAL);
        core.setGradientType(GradientDrawable.RADIAL_GRADIENT);
        core.setGradientRadius(dp(c, 110));
        core.setGradientCenter(0.35f, 0.3f);
        core.setColors(on ? new int[]{0xFFF3DBA2, 0xFFC8A04A, 0xFF6F5320}
                          : new int[]{0x26F1E7D3, 0x12F1E7D3, 0x06F1E7D3});
        GradientDrawable sheen = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{0x55FFFFFF, 0x00FFFFFF, 0x00FFFFFF});
        sheen.setShape(GradientDrawable.OVAL);
        LayerDrawable layers = new LayerDrawable(new Drawable[]{ring, core, sheen});
        layers.setLayerInset(1, inset, inset, inset, inset);
        layers.setLayerInset(2, inset, inset, inset, inset);
        return layers;
    }
}
