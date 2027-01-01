package com.qianqian.effectcraftadmin;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.app.TimePickerDialog;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Calendar;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class MainActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private String server = "";
    private String adminToken = "";
    // Keep a valid cloud admin session when a transient network error interrupts refresh.
    private boolean hasLoadedUsers = false;
    private LinearLayout root;
    private LinearLayout rows;
    private EditText usernameInput;
    private EditText passwordInput;
    private EditText searchInput;
    private Button loginButton;
    private TextView loginStatus;
    private boolean accountServiceToggleChanging = false;
    private boolean accountServiceStateLoaded = false;
    private boolean accountServiceEnabled = true;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().setStatusBarColor(Color.rgb(245, 247, 250));
        getWindow().setNavigationBarColor(Color.rgb(245, 247, 250));
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        server = configuredAccountServer();
        String savedServer = getPreferences(MODE_PRIVATE).getString("server", "");
        adminToken = !server.isEmpty() && savedServer.equals(server)
            ? getPreferences(MODE_PRIVATE).getString("admin_token", "") : "";
        if (!savedServer.isEmpty() && !savedServer.equals(server)) getPreferences(MODE_PRIVATE).edit().remove("admin_token").remove("server").apply();
        if (!adminToken.isEmpty()) { showConnecting("正在验证 Cloudflare 云端管理员账号…"); loadUsers(""); }
        else showLogin();
    }

    private boolean isCloudflareMode() {
        return CloudflareProxyPool.isCloudflareUrl(server);
    }

    private String configuredAccountServer() {
        String configured = BuildConfig.ACCOUNT_API_URL == null ? "" : BuildConfig.ACCOUNT_API_URL.trim();
        return CloudflareProxyPool.isCloudflareUrl(configured) ? trimServer(configured) : "";
    }

    private void loadAccountServiceState(Switch control) {
        if (accountServiceStateLoaded) {
            accountServiceToggleChanging = true;
            control.setChecked(accountServiceEnabled);
            accountServiceToggleChanging = false;
            control.setEnabled(true);
            return;
        }
        control.setEnabled(false);
        requestAsync("GET", "/v1/admin/account-service", null, true, result -> {
            JSONObject state = result == null ? null : result.optJSONObject("account_service");
            if (state == null) {
                toast("读取云端账号服务器状态失败；开关保持不可用，请检查网络后刷新");
                control.setEnabled(false);
                return;
            }
            accountServiceEnabled = state.optBoolean("enabled", true);
            accountServiceStateLoaded = true;
            accountServiceToggleChanging = true;
            control.setChecked(accountServiceEnabled);
            accountServiceToggleChanging = false;
            control.setEnabled(true);
        });
    }

    private void setAccountServiceEnabled(boolean enabled, Switch control) {
        if (accountServiceToggleChanging || !accountServiceStateLoaded) return;
        boolean previous = accountServiceEnabled;
        control.setEnabled(false);
        JSONObject body = new JSONObject();
        try {
            body.put("enabled", enabled);
        } catch (Exception error) {
            control.setEnabled(true);
            toast("无法生成服务器开关请求");
            return;
        }
        requestAsync("POST", "/v1/admin/account-service", body, true, result -> {
            JSONObject state = result == null ? null : result.optJSONObject("account_service");
            if (state == null) {
                accountServiceToggleChanging = true;
                control.setChecked(previous);
                accountServiceToggleChanging = false;
                toast("云端服务器切换未确认，已恢复原开关状态");
                control.setEnabled(true);
                return;
            }
            accountServiceEnabled = state.optBoolean("enabled", previous);
            accountServiceToggleChanging = true;
            control.setChecked(accountServiceEnabled);
            accountServiceToggleChanging = false;
            toast(accountServiceEnabled
                ? "Cloudflare 云端账号服务器已开启，所有用户可以继续注册、登录和验证"
                : "Cloudflare 云端账号服务器已关闭，所有用户的注册、登录和账号验证均已暂停");
            control.setEnabled(true);
        });
    }

    private void addAccountServiceToggle(LinearLayout parent) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        TextView label = text("云端账号服务器开关（全体用户）", 14, true);
        row.addView(label, new LinearLayout.LayoutParams(0, dp(48), 1));
        Switch control = new Switch(this);
        control.setTextOn("开启");
        control.setTextOff("关闭");
        control.setChecked(accountServiceEnabled);
        control.setEnabled(false);
        control.setOnCheckedChangeListener((button, enabled) -> setAccountServiceEnabled(enabled, control));
        row.addView(control, new LinearLayout.LayoutParams(-2, dp(48)));
        parent.addView(row);
        parent.addView(text(
            "开启：全体用户可使用账号服务。关闭：云端立即拒绝所有用户的注册、登录和账号验证；在线用户收到状态推送并锁定。管理员仍可登录本管理版并重新开启。不会删除账号或封禁记录。",
            11, false
        ));
        loadAccountServiceState(control);
    }

    /** Cloudflare Worker/D1 is the sole account authority for both APKs. */
    private void addCloudServicePanel(LinearLayout page) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(12), dp(10), dp(12), dp(10));
        panel.setBackground(rounded(Color.WHITE));
        panel.addView(text("Cloudflare 云端账号服务器", 16, true));
        if (isCloudflareMode()) {
            panel.addView(text("主 APK 与管理 APK 共用 Cloudflare Worker 和 D1 账号库。管理员可在此统一开启或暂停注册、登录和账号验证。", 12, false));
            addAccountServiceToggle(panel);
        } else {
            panel.addView(text("云端服务器配置无效。为保护账号安全，已停止请求；不会回退到本机或局域网服务器。", 12, false));
        }
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.bottomMargin = dp(10);
        page.addView(panel, params);
    }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private TextView text(String value, int size, boolean bold) {
        TextView v = new TextView(this);
        v.setText(value);
        v.setTextSize(size);
        v.setTextColor(Color.rgb(30, 35, 45));
        if (bold) v.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        v.setGravity(Gravity.CENTER_VERTICAL);
        return v;
    }

    private GradientDrawable rounded(int color) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(color);
        d.setCornerRadius(dp(12));
        return d;
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(dp(18), dp(18), dp(18), dp(18));
        l.setBackgroundColor(Color.rgb(245, 247, 250));
        return l;
    }

    private EditText field(String hint, boolean password) {
        EditText e = new EditText(this);
        e.setSingleLine(true);
        e.setTextSize(15);
        e.setHint(hint);
        e.setPadding(dp(13), 0, dp(13), 0);
        e.setBackground(rounded(Color.WHITE));
        e.setInputType(password ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD : InputType.TYPE_CLASS_TEXT);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(50));
        p.bottomMargin = dp(10);
        return e;
    }

    private Button button(String label) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(14);
        return b;
    }

    private void setRoot(LinearLayout content) {
        // Keep one attached root view for the Activity lifetime. Replacing the
        // entire content view during login/loading transitions can expose the
        // window background for a frame (a visible black flash on some OEM ROMs).
        if (root == null) {
            root = content;
            setContentView(root);
            return;
        }
        if (root == content) return;
        root.setPadding(
            content.getPaddingLeft(), content.getPaddingTop(),
            content.getPaddingRight(), content.getPaddingBottom()
        );
        root.setBackground(content.getBackground());
        root.removeAllViews();
        while (content.getChildCount() > 0) {
            View child = content.getChildAt(0);
            content.removeViewAt(0);
            root.addView(child);
        }
        root.setVisibility(View.VISIBLE);
        root.invalidate();
    }

    private void showConnecting(String message) {
        LinearLayout page = column();
        page.addView(text("Ae账号管理", 24, true), new LinearLayout.LayoutParams(-1, dp(56)));
        TextView status = text(message, 15, false);
        page.addView(status, new LinearLayout.LayoutParams(-1, dp(64)));
        page.addView(text("正在通过 HTTPS 连接统一 Cloudflare 云端账号服务；必要时检测可用的 TLS 代理线路。", 12, false));
        Button retry = button("重新连接");
        retry.setOnClickListener(v -> {
            showConnecting("正在重新连接 Cloudflare 云端账号数据库…");
            loadUsers(searchInput == null ? "" : searchInput.getText().toString());
        });
        page.addView(retry, new LinearLayout.LayoutParams(-1, dp(48)));
        Button logout = button("返回管理员登录");
        logout.setOnClickListener(v -> {
            adminToken = "";
            getPreferences(MODE_PRIVATE).edit().remove("admin_token").apply();
            showLogin();
        });
        page.addView(logout, new LinearLayout.LayoutParams(-1, dp(48)));
        setRoot(page);
    }

    private void showLogin() {
        LinearLayout page = column();
        TextView title = text("Ae 账号管理", 24, true);
        page.addView(title, new LinearLayout.LayoutParams(-1, dp(56)));
        page.addView(text("管理端连接统一 Cloudflare HTTPS 账号服务；主 APK 和管理 APK 共用同一 D1 账号数据库。", 14, false));
        if (!isCloudflareMode()) page.addView(text("云端服务器配置无效。为保护账号安全，不会连接本机、局域网或其他备用账号服务器。", 13, false));
        page.addView(text("账号服务连接已自动配置", 12, false));
        // The endpoint remains internal configuration and is never rendered in the admin UI.
        page.addView(text("管理员账号", 13, true));
        usernameInput = field("admin", false);
        usernameInput.setText("admin");
        page.addView(usernameInput);
        page.addView(text("管理员密码", 13, true));
        passwordInput = field("输入云端管理员密码", true);
        page.addView(passwordInput);
        loginButton = button("登录管理后台");
        page.addView(loginButton, new LinearLayout.LayoutParams(-1, dp(52)));
        loginStatus = text("请输入 Cloudflare 账号服务的管理员密码。", 12, false);
        loginStatus.setTextColor(Color.rgb(95, 103, 115));
        page.addView(loginStatus, new LinearLayout.LayoutParams(-1, dp(36)));
        loginButton.setOnClickListener(v -> doAdminLogin());
        page.addView(text("管理员账号固定为 admin。管理员密码由 Cloudflare 云端部署配置管理。", 12, false));
        setRoot(page);
    }

    private void doAdminLogin() {
        server = configuredAccountServer();
        String user = usernameInput.getText().toString().trim();
        // The generated admin password contains no spaces. Ignore accidental
        // leading/trailing whitespace added by mobile clipboard or IME input.
        String pass = passwordInput.getText().toString().trim();
        server = configuredAccountServer();
        if (server.isEmpty() || user.isEmpty() || pass.isEmpty()) {
            toast("管理员连接配置不可用，请检查管理端设置。");
            return;
        }
        JSONObject body = new JSONObject();
        try { body.put("username", user); body.put("password", pass); } catch (Exception ignored) {}
        if (loginButton != null) {
            loginButton.setEnabled(false);
            loginButton.setText("正在验证…");
        }
        if (loginStatus != null) loginStatus.setText(isCloudflareMode()
            ? "正在通过 HTTPS / 公开代理隧道验证 Cloudflare 管理员账号…"
            : "正在等待本机 SQLite 服务就绪并校验管理员密码…");
        requestAsync("POST", "/v1/admin/login", body, false, result -> {
            if (result == null) {
                if (loginButton != null) {
                    loginButton.setEnabled(true);
                    loginButton.setText("登录管理后台");
                }
                // requestAsync writes the precise diagnosis after this callback.
                if (loginStatus != null) loginStatus.setText("验证未完成，正在显示具体失败原因…");
                return;
            }
            try {
                adminToken = result.getString("token");
                getPreferences(MODE_PRIVATE).edit().putString("server", server).putString("admin_token", adminToken).apply();
                showConnecting("密码验证成功，正在读取账号列表…");
                loadUsers("");
            } catch (Exception e) {
                toast("管理员登录返回数据不正确");
                if (loginButton != null) {
                    loginButton.setEnabled(true);
                    loginButton.setText("登录管理后台");
                }
                if (loginStatus != null) loginStatus.setText("登录返回内容异常，请重试。");
            }
        });
    }

    private String trimServer(String value) {
        String s = value.trim();
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        return s;
    }

    // Keep the endpoint private even when low-level network exceptions include a URL or IP.
    private String hideServerEndpoint(String message) {
        if (message == null || message.isEmpty()) return message;
        String safe = message;
        String configured = server == null ? "" : server.trim();
        if (!configured.isEmpty()) safe = safe.replace(configured, "安全连接线路");
        try {
            if (!configured.isEmpty()) {
                URL endpoint = new URL(configured);
                String host = endpoint.getHost();
                if (host != null && !host.isEmpty()) safe = safe.replace(host, "安全连接线路");
                if (endpoint.getPort() > 0) safe = safe.replace(":" + endpoint.getPort(), "");
            }
        } catch (Exception ignored) {}
        return safe;
    }


    private interface JsonCallback { void done(JSONObject result); }

    private void requestAsync(String method, String path, JSONObject body, boolean auth, JsonCallback callback) {
        io.execute(() -> {
            JSONObject result = null;
            String error = null;
            try {
                if (server == null || server.isEmpty() || !CloudflareProxyPool.isCloudflareUrl(server)) {
                    throw new java.io.IOException("Cloudflare HTTPS 服务器配置无效；已阻止本机或局域网回退。");
                }
                CloudflareProxyPool.ApiResponse response = CloudflareProxyPool.request(
                    getApplicationContext(), server, method, path, body, auth ? adminToken : ""
                );
                int code = response.status;
                JSONObject parsed = response.body;

                if (code >= 200 && code < 300) {
                    result = parsed;
                } else {
                    Object detail = parsed.opt("detail");
                    if (detail instanceof JSONObject) error = ((JSONObject) detail).optString("message", detail.toString());
                    else error = detail == null ? ("HTTP " + code) : detail.toString();
                    if ((code == 401 || code == 403) && auth) {
                        adminToken = "";
                        error = "管理员登录已失效：" + error;
                        getPreferences(MODE_PRIVATE).edit().remove("admin_token").apply();
                    }
                }
            } catch (Exception e) {
                error = "无法连接 Cloudflare 云端账号服务：" + (e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage());
            }
            JSONObject finalResult = result;
            String finalError = error;
            runOnUiThread(() -> {
                String safeError = finalError == null ? null : hideServerEndpoint(finalError);
                if (safeError != null) {
                    toast(safeError);
                    if (auth && (safeError.contains("401") || safeError.contains("登录已失效")
                        || safeError.contains("账号权限不足"))) showLogin();
                }
                if (callback != null) callback.done(finalResult);
                if (safeError != null && "/v1/admin/login".equals(path) && loginStatus != null) {
                    loginStatus.setText("登录失败诊断：" + safeError);
                }
            });
        });
    }

    private void loadUsers(String query) {
        String encoded;
        try { encoded = URLEncoder.encode(query, "UTF-8"); } catch (Exception e) { encoded = ""; }
        requestAsync("GET", "/v1/admin/users?q=" + encoded, null, true, result -> {
            if (result == null) {
                // requestAsync clears the token only for an actual 401/403 response.
                // A timeout, DNS failure, proxy outage or HTTP 5xx must not log the
                // administrator out or discard a still-valid cloud session.
                if (adminToken.isEmpty()) {
                    hasLoadedUsers = false;
                    showLogin();
                } else if (hasLoadedUsers) {
                    // Keep the last successfully loaded list visible; the user can retry.
                    toast("云端刷新暂时失败，已保留当前账号列表和登录状态，请检查网络后重试");
                } else {
                    showConnecting(isCloudflareMode()
                        ? "云端连接暂时失败，管理员登录状态已保留，可点击重新连接。"
                        : "账号服务暂时无法连接，管理员登录状态已保留，可点击重新连接。");
                }
                return;
            }
            JSONArray users = result.optJSONArray("users");
            int totalCount = result.optInt("total_count", users == null ? 0 : users.length());
            String latestCreatedAt = result.optString("latest_created_at", "");
            String accountSource = result.optString("account_source", "Cloudflare D1 云端共享账号库");
            hasLoadedUsers = true;
            showUsers(users, totalCount, latestCreatedAt, accountSource);
        });
    }

    private void showUsers(JSONArray users, int totalCount, String latestCreatedAt, String accountSource) {
        LinearLayout page = column();
        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = text("账号管理 · 共 " + totalCount + " 个账号", 22, true);
        top.addView(title, new LinearLayout.LayoutParams(0, dp(48), 1));
        Button refresh = button("刷新");
        top.addView(refresh);
        refresh.setOnClickListener(v -> loadUsers(searchInput == null ? "" : searchInput.getText().toString()));
        page.addView(top);
        String latestLabel = latestCreatedAt == null || latestCreatedAt.isEmpty()
            ? "尚无注册记录" : "最近注册：" + latestCreatedAt;
        page.addView(text("数据源：" + accountSource + "  ·  " + latestLabel, 11, false));
        if (users != null && users.length() < totalCount) {
            page.addView(text("当前显示最近 " + users.length() + " 个账号，共 " + totalCount + " 个；可使用搜索定位账号。", 11, false));
        }
        addCloudServicePanel(page);
        addWhitelistPanel(page);
        searchInput = field("搜索 QQ号 / 微信号 / 名字", false);
        page.addView(searchInput);
        Button search = button("搜索账号");
        page.addView(search, new LinearLayout.LayoutParams(-1, dp(46)));
        search.setOnClickListener(v -> loadUsers(searchInput.getText().toString()));
        // Keep the whole admin page scrollable. Previously only the user rows
        // lived in a weighted ScrollView, while the server and whitelist panels
        // stayed outside it; on short screens this could collapse the list area
        // and make the ban/unban actions unreachable.
        rows = new LinearLayout(this);
        rows.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams rowsParams = new LinearLayout.LayoutParams(-1, -2);
        rowsParams.topMargin = dp(12);
        page.addView(rows, rowsParams);
        Button logout = button("退出管理员账号");
        page.addView(logout, new LinearLayout.LayoutParams(-1, dp(46)));
        logout.setOnClickListener(v -> {
            adminToken = "";
            getPreferences(MODE_PRIVATE).edit().remove("admin_token").apply();
            showLogin();
        });
        ScrollView pageScroll = new ScrollView(this);
        pageScroll.setFillViewport(true);
        pageScroll.setVerticalScrollBarEnabled(true);
        pageScroll.setClipToPadding(false);
        pageScroll.addView(page, new ScrollView.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));
        LinearLayout screen = new LinearLayout(this);
        screen.setOrientation(LinearLayout.VERTICAL);
        screen.addView(pageScroll, new LinearLayout.LayoutParams(-1, -1));
        setRoot(screen);
        if (users == null) return;
        for (int i = 0; i < users.length(); i++) {
            JSONObject user = users.optJSONObject(i);
            if (user == null) continue;
            addUserRow(user);
        }
        page.invalidate();
    }

    private void addWhitelistPanel(LinearLayout page) {
        if (!isCloudflareMode()) return;
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(12), dp(10), dp(12), dp(10));
        panel.setBackground(rounded(Color.WHITE));
        panel.addView(text("注册 / 登录白名单", 18, true));
        panel.addView(text(
            "只有加入白名单的 QQ号或微信号才可以注册和登录。已有账号在启用白名单时已自动迁入。",
            12, false
        ));
        EditText qqInput = field("添加 QQ号（可留空）", false);
        EditText wechatInput = field("添加微信号（可留空）", false);
        panel.addView(qqInput);
        panel.addView(wechatInput);
        Button add = button("加入白名单");
        panel.addView(add, new LinearLayout.LayoutParams(-1, dp(44)));
        LinearLayout entries = new LinearLayout(this);
        entries.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams entriesParams = new LinearLayout.LayoutParams(-1, -2);
        entriesParams.topMargin = dp(8);
        panel.addView(entries, entriesParams);
        add.setOnClickListener(v -> {
            String qq = qqInput.getText().toString().trim();
            String wechat = wechatInput.getText().toString().trim();
            if (qq.isEmpty() && wechat.isEmpty()) {
                toast("请填写 QQ号或微信号");
                return;
            }
            JSONObject body = new JSONObject();
            try { body.put("qq", qq); body.put("wechat", wechat); }
            catch (Exception error) { toast("无法生成白名单请求"); return; }
            add.setEnabled(false);
            requestAsync("POST", "/v1/admin/whitelist", body, true, result -> {
                add.setEnabled(true);
                if (result != null) {
                    int added = result.optInt("added", 0);
                    qqInput.setText("");
                    wechatInput.setText("");
                    toast(added > 0 ? "已加入 " + added + " 条白名单" : "这些号码已经在白名单中");
                    renderWhitelistEntries(entries, result.optJSONArray("entries"));
                }
            });
        });
        page.addView(panel, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout.LayoutParams panelParams = (LinearLayout.LayoutParams) panel.getLayoutParams();
        panelParams.bottomMargin = dp(10);
        panel.setLayoutParams(panelParams);
        loadWhitelistEntries(entries);
    }

    private void loadWhitelistEntries(LinearLayout container) {
        requestAsync("GET", "/v1/admin/whitelist", null, true, result -> {
            if (result != null) renderWhitelistEntries(container, result.optJSONArray("entries"));
        });
    }

    private void renderWhitelistEntries(LinearLayout container, JSONArray entries) {
        container.removeAllViews();
        TextView heading = text("白名单号码 · 共 " + (entries == null ? 0 : entries.length()) + " 条", 14, true);
        container.addView(heading);
        if (entries == null || entries.length() == 0) {
            container.addView(text("目前没有白名单号码；普通用户暂时不能注册或登录。", 12, false));
            return;
        }
        for (int i = 0; i < entries.length(); i++) {
            JSONObject entry = entries.optJSONObject(i);
            if (entry == null) continue;
            String id = entry.optString("id", "");
            String kind = entry.optString("kind", "");
            String value = entry.optString("value", "");
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(8), dp(4), dp(4), dp(4));
            row.setBackground(rounded(Color.rgb(246, 248, 251)));
            TextView label = text(("qq".equals(kind) ? "QQ号：" : "微信号：") + value, 13, true);
            row.addView(label, new LinearLayout.LayoutParams(0, dp(42), 1));
            Button remove = button("移除");
            row.addView(remove);
            LinearLayout.LayoutParams rowParams = new LinearLayout.LayoutParams(-1, -2);
            rowParams.topMargin = dp(5);
            container.addView(row, rowParams);
            remove.setOnClickListener(v -> new AlertDialog.Builder(this)
                .setTitle("移除白名单")
                .setMessage("确定从白名单移除 " + value + " 吗？移除后，该号码不能再注册或登录。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认移除", (dialog, which) -> {
                    JSONObject body = new JSONObject();
                    try { body.put("id", id); } catch (Exception ignored) {}
                    remove.setEnabled(false);
                    requestAsync("POST", "/v1/admin/whitelist/remove", body, true, result -> {
                        if (result != null) {
                            toast("已从白名单移除");
                            loadWhitelistEntries(container);
                        } else {
                            remove.setEnabled(true);
                        }
                    });
                }).show());
        }
    }

    private void updateVisibleUser(JSONObject user) {
        if (user == null || rows == null) return;
        String id = user.optString("id");
        for (int i = 0; i < rows.getChildCount(); i++) {
            View child = rows.getChildAt(i);
            if (id.equals(child.getTag())) {
                rows.removeViewAt(i);
                break;
            }
        }
        addUserRow(user);
    }

    private void addUserRow(JSONObject user) {
        String id = user.optString("id");
        String name = user.optString("name", "未命名");
        String qq = user.optString("qq", "");
        String wechat = user.optString("wechat", "");
        String until = user.optString("banned_until", "");
        boolean permanent = "PERMANENT".equalsIgnoreCase(until);
        boolean banned = permanent || (!until.isEmpty() && !until.equals("null"));
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(10), dp(9), dp(8), dp(9));
        row.setBackground(rounded(Color.WHITE));
        row.setTag(id);
        LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(-1, ViewGroup.LayoutParams.WRAP_CONTENT);
        rp.bottomMargin = dp(8);
        rows.addView(row, rp);

        String avatarUrl = user.optString("avatar_url", "");
        if (!avatarUrl.isEmpty()) {
            ImageView avatar = new ImageView(this);
            avatar.setScaleType(ImageView.ScaleType.CENTER_CROP);
            avatar.setBackground(rounded(Color.rgb(66, 105, 180)));
            avatar.setClipToOutline(true);
            row.addView(avatar, new LinearLayout.LayoutParams(dp(46), dp(46)));
            loadAvatar(avatar, avatarUrl);
        } else {
            TextView avatar = text(name.isEmpty() ? "?" : name.substring(0, 1), 20, true);
            avatar.setGravity(Gravity.CENTER);
            avatar.setTextColor(Color.WHITE);
            avatar.setBackground(rounded(Color.rgb(66, 105, 180)));
            row.addView(avatar, new LinearLayout.LayoutParams(dp(46), dp(46)));
        }

        LinearLayout info = new LinearLayout(this);
        info.setOrientation(LinearLayout.VERTICAL);
        info.setPadding(dp(10), 0, dp(6), 0);
        TextView label = text(name, 15, true);
        TextView ids = text("QQ " + qq + "  ·  微信 " + wechat, 11, false);
        ids.setTextColor(Color.rgb(95, 103, 115));
        info.addView(label);
        info.addView(ids);
        if (banned) {
            TextView ban = text(permanent ? "永久封号" : "封禁至 " + until, 10, true);
            ban.setTextColor(Color.rgb(180, 58, 58));
            info.addView(ban);
        }
        row.addView(info, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));

        // Keep both actions visible for every account. Reapplying a ban is allowed
        // so the administrator can extend or change its expiry; unban is disabled
        // only when the account is not currently banned.
        LinearLayout actions = new LinearLayout(this);
        actions.setOrientation(LinearLayout.HORIZONTAL);
        actions.setGravity(Gravity.CENTER_VERTICAL);

        Button banButton = button("封禁");
        Button unbanButton = button("解禁");
        unbanButton.setEnabled(banned);

        LinearLayout.LayoutParams actionParams = new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, dp(42)
        );
        actionParams.leftMargin = dp(3);
        actionParams.rightMargin = dp(3);
        actions.addView(banButton, actionParams);
        actions.addView(unbanButton, actionParams);
        row.addView(actions, new LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        ));

        row.setOnClickListener(v -> showUserDetails(user));
        banButton.setOnClickListener(v -> chooseBan(id));
        unbanButton.setOnClickListener(v -> unban(id));
    }

    private void loadAvatar(ImageView view, String uri) {
        io.execute(() -> {
            HttpURLConnection c = null;
            try {
                Bitmap bitmap;
                final String localPrefix = "data:image/jpeg;base64,";
                if (uri.startsWith(localPrefix)) {
                    // Account avatars selected from the Android Photo Picker are
                    // compact JPEG data URIs stored directly in the local account DB.
                    byte[] bytes = Base64.decode(uri.substring(localPrefix.length()), Base64.DEFAULT);
                    if (bytes.length == 0 || bytes.length > 96 * 1024) return;
                    bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                } else {
                    c = (HttpURLConnection) new URL(uri).openConnection();
                    c.setConnectTimeout(5000);
                    c.setReadTimeout(5000);
                    c.setInstanceFollowRedirects(true);
                    try (InputStream in = c.getInputStream()) {
                        bitmap = BitmapFactory.decodeStream(in);
                    }
                }
                if (bitmap != null) runOnUiThread(() -> view.setImageBitmap(bitmap));
            } catch (Exception ignored) {
                // Keep the colored placeholder when the optional avatar cannot be loaded.
            } finally {
                if (c != null) c.disconnect();
            }
        });
    }

    private void showUserDetails(JSONObject user) {
        String avatar = user.optString("avatar_url");
        String avatarDescription = avatar.startsWith("data:image/")
            ? "本机相册头像（已压缩保存）" : avatar;
        String message = "名字：" + user.optString("name") +
                "\nQQ号：" + user.optString("qq") +
                "\n微信号：" + user.optString("wechat") +
                "\n注册时间：" + user.optString("created_at") +
                "\n头像：" + avatarDescription +
                "\n封禁截止：" + ("PERMANENT".equalsIgnoreCase(user.optString("banned_until")) ? "永久封号" : user.optString("banned_until")) +
                "\n封禁原因：" + user.optString("ban_reason");
        new AlertDialog.Builder(this).setTitle("账号个人信息")
                .setMessage(message)
                .setPositiveButton("OK", null).show();
    }

    private void chooseBan(String id) {
        new AlertDialog.Builder(this)
                .setTitle("选择封禁方式")
                .setItems(new String[]{"定时封禁", "永久封号"}, (dialog, which) -> {
                    if (which == 0) chooseTimedBan(id);
                    else askBanReason(id, null);
                })
                .show();
    }

    private void chooseTimedBan(String id) {
        Calendar selected = Calendar.getInstance();
        new DatePickerDialog(this, (view, year, month, day) -> {
            selected.set(Calendar.YEAR, year);
            selected.set(Calendar.MONTH, month);
            selected.set(Calendar.DAY_OF_MONTH, day);
            new TimePickerDialog(this, (timeView, hour, minute) -> {
                selected.set(Calendar.HOUR_OF_DAY, hour);
                selected.set(Calendar.MINUTE, minute);
                selected.set(Calendar.SECOND, 0);
                selected.set(Calendar.MILLISECOND, 0);
                askBanReason(id, selected);
            }, selected.get(Calendar.HOUR_OF_DAY), selected.get(Calendar.MINUTE), true).show();
        }, selected.get(Calendar.YEAR), selected.get(Calendar.MONTH), selected.get(Calendar.DAY_OF_MONTH)).show();
    }

    private void askBanReason(String id, Calendar until) {
        EditText reason = new EditText(this);
        reason.setHint("填写封禁原因（必填）");
        reason.setMinLines(2);
        reason.setGravity(Gravity.TOP);
        new AlertDialog.Builder(this).setTitle(until == null ? "确认永久封号" : "确认定时封禁")
                .setMessage(until == null ? "该账号将永久无法登录，只有管理员手动解封后才能恢复。" : "封禁截止：" + until.getTime())
                .setView(reason)
                .setNegativeButton("取消", null)
                .setPositiveButton("确认封禁", (dialog, which) -> {
                    String why = reason.getText().toString().trim();
                    if (why.isEmpty()) { toast("请填写封禁原因"); return; }
                    JSONObject body = new JSONObject();
                    try {
                        body.put("banned_until", until == null ? "PERMANENT" : Instant.ofEpochMilli(until.getTimeInMillis()).toString());
                        body.put("reason", why);
                    } catch (Exception ignored) {}
                    requestAsync("POST", "/v1/admin/users/" + id + "/ban", body, true, result -> {
                        if (result != null) {
                            int delivered = result.optInt("notification_delivered", 0);
                            String action = until == null ? "已永久封号" : "已定时封禁";
                            toast(delivered > 0
                                ? action + "，并已通知在线 Ae 设备（" + delivered + " 个连接）"
                                : action + "记录已保存；未发现在线 Ae 连接，对方下次联网或打开 Ae 时核验");
                            updateVisibleUser(result.optJSONObject("user"));
                        }
                    });
                }).show();
    }

    private void unban(String id) {
        new AlertDialog.Builder(this).setTitle("取消封禁")
                .setMessage("确定取消该账号的封禁吗？在线用户收到通知并验证后即可恢复；离线用户下次打开 Ae 时恢复。")
                .setNegativeButton("取消", null)
                .setPositiveButton("确认取消封禁", (dialog, which) -> {
                    JSONObject body = new JSONObject();
                    try { body.put("banned_until", JSONObject.NULL); body.put("reason", ""); } catch (Exception ignored) {}
                    requestAsync("POST", "/v1/admin/users/" + id + "/ban", body, true, result -> {
                        if (result != null) {
                            int delivered = result.optInt("notification_delivered", 0);
                            toast(delivered > 0
                                ? "已解禁，并已通知在线 Ae 设备（" + delivered + " 个连接）"
                                : "解禁记录已保存；对方下次联网或打开 Ae 时核验");
                            updateVisibleUser(result.optJSONObject("user"));
                        }
                    });
                }).show();
    }

    private void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    @Override protected void onDestroy() { super.onDestroy(); io.shutdownNow(); }
}
