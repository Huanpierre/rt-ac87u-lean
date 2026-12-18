<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Transitional//EN" "http://www.w3.org/TR/xhtml1/DTD/xhtml1-transitional.dtd">
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
<meta http-equiv="X-UA-Compatible" content="IE=Edge"/>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8" />
<meta HTTP-EQUIV="Pragma" CONTENT="no-cache">
<meta HTTP-EQUIV="Expires" CONTENT="-1">
<link rel="shortcut icon" href="images/favicon.png">
<link rel="icon" href="images/favicon.png">
<title><#Web_Title#> - Port Isolation</title>
<link rel="stylesheet" type="text/css" href="index_style.css">
<link rel="stylesheet" type="text/css" href="form_style.css">
<link rel="stylesheet" type="text/css" href="other.css">
<link rel="stylesheet" type="text/css" href="/lean_theme.css">
<script type="text/javascript" src="/state.js"></script>
<script type="text/javascript" src="/general.js"></script>
<script type="text/javascript" src="/popup.js"></script>
<script type="text/javascript" src="/help.js"></script>
<style>
.piso_port { display:inline-block; margin-right:18px; white-space:nowrap; }
.piso_note { color:#FFCC00; margin-top:6px; }
#piso_status { font-weight:bold; }
</style>
<script>
var piso_enable_orig = '<% nvram_get("portiso_enable"); %>';
var piso_ports_orig = '<% nvram_get("portiso_ports"); %>';

function initial(){
	show_menu();
	var ports = piso_ports_orig.split(" ");
	for (var i = 2; i <= 4; i++)	/* LAN 1 goes through the 5 GHz module: never isolated */
		document.getElementById("piso_lan" + i).checked = (ports.indexOf(String(i)) != -1);
	if (wans_dualwan_array.indexOf("lan") != -1 || '<% nvram_get("switch_stb_x"); %>' > 0)
		document.getElementById("piso_conflict").style.display = "";
	toggle_fields();
}

function chosen_ports(){
	var ports = [];
	for (var i = 2; i <= 4; i++)
		if (document.getElementById("piso_lan" + i).checked)
			ports.push(String(i));
	return ports;
}

function toggle_fields(){
	var on = document.form.portiso_enable[0].checked;
	document.getElementById("piso_ports_tr").style.display = on ? "" : "none";
	document.getElementById("piso_router_tr").style.display = on ? "" : "none";
	document.getElementById("piso_lan_tr").style.display = on ? "" : "none";
}

function applyRule(){
	var on = document.form.portiso_enable[0].checked;
	var ports = chosen_ports();
	if (on && ports.length == 0){
		alert("Choose at least one LAN port to isolate.");
		return;
	}
	document.form.portiso_ports.value = ports.join(" ");
	if (document.form.portiso_ports.value == piso_ports_orig && (on ? "1" : "0") == piso_enable_orig &&
	    document.form.portiso_router.value == '<% nvram_get("portiso_router"); %>' &&
	    document.form.portiso_lan.value == '<% nvram_get("portiso_lan"); %>'){
		alert("Nothing has changed.");
		return;
	}
	showLoading();
	document.form.submit();
}
</script>
</head>

<body onload="initial();" onunLoad="return unload_body();">
<div id="TopBanner"></div>
<div id="Loading" class="popup_bg"></div>
<iframe name="hidden_frame" id="hidden_frame" src="" width="0" height="0" frameborder="0"></iframe>

<form method="post" name="form" id="ruleForm" action="/start_apply.htm" target="hidden_frame">
<input type="hidden" name="productid" value="<% nvram_get("productid"); %>">
<input type="hidden" name="current_page" value="Advanced_PortIsolation_Content.asp">
<input type="hidden" name="next_page" value="Advanced_PortIsolation_Content.asp">
<input type="hidden" name="modified" value="0">
<input type="hidden" name="action_mode" value="apply">
<input type="hidden" name="action_script" value="reboot">
<input type="hidden" name="action_wait" value="<% nvram_get("reboot_time"); %>">
<input type="hidden" name="preferred_lang" id="preferred_lang" value="<% nvram_get("preferred_lang"); %>">
<input type="hidden" name="firmver" value="<% nvram_get("firmver"); %>">
<input type="hidden" name="portiso_ports" value="<% nvram_get("portiso_ports"); %>">
<table class="content" align="center" cellpadding="0" cellspacing="0">
	<tr>
		<td width="17">&nbsp;</td>
		<td valign="top" width="202">
			<div id="mainMenu"></div>
			<div id="subMenu"></div>
		</td>
		<td valign="top">
			<div id="tabMenu" class="submenuBlock"></div>
			<table width="98%" border="0" align="left" cellpadding="0" cellspacing="0">
				<tr>
					<td align="left" valign="top">
						<table width="760px" border="0" cellpadding="5" cellspacing="0" class="FormTitle" id="FormTitle">
							<tbody>
								<tr>
									<td bgcolor="#4D595D" valign="top">
										<div>&nbsp;</div>
										<div class="formfonttitle"><#menu5_2#> - Port Isolation</div>
										<div style="margin:10px 0 10px 5px;" class="splitLine"></div>
										<div class="formfontdesc">
											Devices plugged into an isolated LAN port (or into a switch on it) get their address and
											DNS from this router and can use the internet, but cannot see or reach anything else:
											not your other computers, not Wi-Fi devices, and not this router's settings.
											Devices on isolated ports can still reach each other.
											<br/><br/>
											Saving restarts the router, which takes about <% nvram_get("reboot_time"); %> seconds.
											Don't isolate the port your own computer is plugged into, or use Wi-Fi to come back here.
										</div>
										<div id="piso_conflict" class="piso_note" style="display:none;">
											Port isolation can't be used while a LAN port is set up as a WAN (Dual WAN) or for IPTV.
										</div>
										<table width="100%" border="1" align="center" cellpadding="4" cellspacing="0" bordercolor="#6b8fa3" class="FormTable">
											<tr>
												<th>Isolate LAN ports</th>
												<td>
													<input type="radio" name="portiso_enable" value="1" onclick="toggle_fields();" <% nvram_match("portiso_enable", "1", "checked"); %>><#checkbox_Yes#>
													<input type="radio" name="portiso_enable" value="0" onclick="toggle_fields();" <% nvram_match("portiso_enable", "0", "checked"); %>><#checkbox_No#>
												</td>
											</tr>
											<tr id="piso_ports_tr">
												<th>Isolated ports<br/><span style="font-weight:normal;">(as labelled on the router)</span></th>
												<td>
													<label class="piso_port"><input type="checkbox" id="piso_lan2"> LAN 2</label>
													<label class="piso_port"><input type="checkbox" id="piso_lan3"> LAN 3</label>
													<label class="piso_port"><input type="checkbox" id="piso_lan4"> LAN 4</label>
													<div style="margin-top:4px;">LAN 1 is wired through the 5 GHz Wi-Fi module, so it can't be isolated: it always stays on the main network.</div>
												</td>
											</tr>
											<tr id="piso_router_tr">
												<th>Isolated devices can open this router's settings (web page, SSH)</th>
												<td>
													<select name="portiso_router" class="input_option">
														<option value="0" <% nvram_match("portiso_router", "0", "selected"); %>>No (recommended)</option>
														<option value="1" <% nvram_match("portiso_router", "1", "selected"); %>>Yes</option>
													</select>
												</td>
											</tr>
											<tr id="piso_lan_tr">
												<th>Isolated devices can reach the rest of your network</th>
												<td>
													<select name="portiso_lan" class="input_option">
														<option value="0" <% nvram_match("portiso_lan", "0", "selected"); %>>No (recommended)</option>
														<option value="1" <% nvram_match("portiso_lan", "1", "selected"); %>>Yes</option>
													</select>
												</td>
											</tr>
											<tr>
												<th>Status</th>
												<td><span id="piso_status"><% nvram_get("portiso_status"); %></span></td>
											</tr>
										</table>
										<div class="apply_gen">
											<input class="button_gen" onclick="applyRule()" type="button" value="<#CTL_apply#>"/>
										</div>
									</td>
								</tr>
							</tbody>
						</table>
					</td>
				</tr>
			</table>
		</td>
		<td width="10" align="center" valign="top">&nbsp;</td>
	</tr>
</table>
</form>
<div id="footer"></div>
</body>
</html>
