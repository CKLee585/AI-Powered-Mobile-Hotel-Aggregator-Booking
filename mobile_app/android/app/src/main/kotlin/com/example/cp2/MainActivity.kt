package com.example.cp2

import android.app.SearchManager
import android.content.ActivityNotFoundException
import android.content.Intent
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity: FlutterActivity() {
    private fun googleSearchIntent() = Intent(Intent.ACTION_WEB_SEARCH).apply {
        setPackage("com.google.android.googlequicksearchbox")
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "herewego/external_search")
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "isGoogleSearchAvailable" -> result.success(
                        googleSearchIntent().resolveActivity(packageManager) != null
                    )
                    "searchGoogle" -> {
                        val query = call.argument<String>("query")?.trim()
                        if (query.isNullOrEmpty() || query.length > 1000) {
                            result.error("INVALID_QUERY", "Invalid search query.", null)
                        } else {
                            val intent = googleSearchIntent().putExtra(SearchManager.QUERY, query)
                            try {
                                if (intent.resolveActivity(packageManager) == null) {
                                    result.success(false)
                                } else {
                                    startActivity(intent)
                                    result.success(true)
                                }
                            } catch (_: ActivityNotFoundException) {
                                result.success(false)
                            } catch (_: SecurityException) {
                                result.success(false)
                            }
                        }
                    }
                    else -> result.notImplemented()
                }
            }
    }
}
