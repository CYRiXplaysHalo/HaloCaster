namespace xemuh2stats
{
    partial class Form1
    {
        /// <summary>
        /// Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        /// Clean up any resources being used.
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        /// <summary>
        /// Required method for Designer support - do not modify
        /// the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            this.components = new System.ComponentModel.Container();
            this.main_tab_control = new System.Windows.Forms.TabControl();
            this.setup_tab_page = new System.Windows.Forms.TabPage();
            this.new_configuration_button = new System.Windows.Forms.Button();
            this.configuration_save_button = new System.Windows.Forms.Button();
            this.settings_group_box = new System.Windows.Forms.GroupBox();
            this.websocket_bind_link_label = new System.Windows.Forms.LinkLabel();
            this.label11 = new System.Windows.Forms.Label();
            this.label13 = new System.Windows.Forms.Label();
            this.websocket_bind_port_text_box = new System.Windows.Forms.TextBox();
            this.label14 = new System.Windows.Forms.Label();
            this.websocket_bind_text_box = new System.Windows.Forms.TextBox();
            this.label12 = new System.Windows.Forms.Label();
            this.label5 = new System.Windows.Forms.Label();
            this.xemu_port_text_box = new System.Windows.Forms.TextBox();
            this.label4 = new System.Windows.Forms.Label();
            this.instance_name_text_box = new System.Windows.Forms.TextBox();
            this.label2 = new System.Windows.Forms.Label();
            this.xemu_path_text_box = new System.Windows.Forms.TextBox();
            this.label3 = new System.Windows.Forms.Label();
            this.groupBox1 = new System.Windows.Forms.GroupBox();
            this.disable_rendering_check_box = new System.Windows.Forms.CheckBox();
            this.profile_disabled_check_box = new System.Windows.Forms.CheckBox();
            this.xemu_browse_button = new System.Windows.Forms.Button();
            this.configuration_combo_box = new System.Windows.Forms.ComboBox();
            this.label1 = new System.Windows.Forms.Label();
            this.xemu_launch_button = new System.Windows.Forms.Button();
            this.theme_toggle_button = new System.Windows.Forms.Button();
            this.players_tab_page = new System.Windows.Forms.TabPage();
            this.players_table = new System.Windows.Forms.DataGridView();
            this.column_player_emblem = new System.Windows.Forms.DataGridViewImageColumn();
            this.column_player_name = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_player_team = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_player_score = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_player_kills = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_player_deaths = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_player_assists = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_kda = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.identity_tab_page = new System.Windows.Forms.TabPage();
            this.identity_table = new System.Windows.Forms.DataGridView();
            this.column_identity_name = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_identity_xuid = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.column_identity_machine = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_stats_tab = new System.Windows.Forms.TabPage();
            this.weapon_player_select = new System.Windows.Forms.ComboBox();
            this.weapon_stat_table = new System.Windows.Forms.DataGridView();
            this.weapon_name_coluimn = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_kills_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_headshot_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_deaths_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_suicide_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_shots_fired_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.weapon_shots_hit_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.debug_tab = new System.Windows.Forms.TabPage();
            this.dump_stats_to_binary_button = new System.Windows.Forms.Button();
            this.debug_table = new System.Windows.Forms.DataGridView();
            this.asdf_1 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.debug_index_column = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.asdf_2 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.asdf_3 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.asdf_4 = new System.Windows.Forms.DataGridViewTextBoxColumn();
            this.obs_tab_page = new System.Windows.Forms.TabPage();
            this.label10 = new System.Windows.Forms.Label();
            this.obs_kills_source_text_box = new System.Windows.Forms.TextBox();
            this.label9 = new System.Windows.Forms.Label();
            this.obs_accuracy_source_text_box = new System.Windows.Forms.TextBox();
            this.groupBox3 = new System.Windows.Forms.GroupBox();
            this.obs_scene_link_refresh_players_button = new System.Windows.Forms.Button();
            this.button1 = new System.Windows.Forms.Button();
            this.obs_scene_link_table = new System.Windows.Forms.DataGridView();
            this.obs_scene_player_scene_column = new System.Windows.Forms.DataGridViewComboBoxColumn();
            this.obs_scene_player_name_column = new System.Windows.Forms.DataGridViewComboBoxColumn();
            this.groupBox2 = new System.Windows.Forms.GroupBox();
            this.obs_status_label = new System.Windows.Forms.Label();
            this.obs_connect_button = new System.Windows.Forms.Button();
            this.label8 = new System.Windows.Forms.Label();
            this.obs_password_text_box = new System.Windows.Forms.TextBox();
            this.label7 = new System.Windows.Forms.Label();
            this.obs_port_text_box = new System.Windows.Forms.TextBox();
            this.label6 = new System.Windows.Forms.Label();
            this.obs_host_text_box = new System.Windows.Forms.TextBox();
            this.main_timer = new System.Windows.Forms.Timer(this.components);
            this.statusStrip1 = new System.Windows.Forms.StatusStrip();
            this.life_cycle_status_label = new System.Windows.Forms.ToolStripStatusLabel();
            this.variant_status_label = new System.Windows.Forms.ToolStripStatusLabel();
            this.game_type_status_label = new System.Windows.Forms.ToolStripStatusLabel();
            this.map_status_label = new System.Windows.Forms.ToolStripStatusLabel();
            this.hook_status_label = new System.Windows.Forms.ToolStripStatusLabel();
            this.events_tab_page = new System.Windows.Forms.TabPage();
            this.game_events_text_box = new System.Windows.Forms.RichTextBox();
            this.spectator_tab_page = new System.Windows.Forms.TabPage();
            this.spectator_settings_group_box = new System.Windows.Forms.GroupBox();
            this.spectator_ip_label = new System.Windows.Forms.Label();
            this.spectator_ip_text_box = new System.Windows.Forms.TextBox();
            this.spectator_port_label = new System.Windows.Forms.Label();
            this.spectator_port_text_box = new System.Windows.Forms.TextBox();
            this.spectator_start_button = new System.Windows.Forms.Button();
            this.spectator_status_label = new System.Windows.Forms.Label();
            this.spectator_clients_label = new System.Windows.Forms.Label();
            this.spectator_telemetry_text_box = new System.Windows.Forms.TextBox();
            this.main_tab_control.SuspendLayout();
            this.setup_tab_page.SuspendLayout();
            this.settings_group_box.SuspendLayout();
            this.groupBox1.SuspendLayout();
            this.players_tab_page.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.players_table)).BeginInit();
            this.identity_tab_page.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.identity_table)).BeginInit();
            this.weapon_stats_tab.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.weapon_stat_table)).BeginInit();
            this.debug_tab.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.debug_table)).BeginInit();
            this.obs_tab_page.SuspendLayout();
            this.groupBox3.SuspendLayout();
            ((System.ComponentModel.ISupportInitialize)(this.obs_scene_link_table)).BeginInit();
            this.groupBox2.SuspendLayout();
            this.statusStrip1.SuspendLayout();
            this.events_tab_page.SuspendLayout();
            this.spectator_tab_page.SuspendLayout();
            this.spectator_settings_group_box.SuspendLayout();
            this.SuspendLayout();
            //
            // main_tab_control
            //
            this.main_tab_control.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.main_tab_control.Controls.Add(this.setup_tab_page);
            this.main_tab_control.Controls.Add(this.players_tab_page);
            this.main_tab_control.Controls.Add(this.identity_tab_page);
            this.main_tab_control.Controls.Add(this.weapon_stats_tab);
            this.main_tab_control.Controls.Add(this.debug_tab);
            this.main_tab_control.Controls.Add(this.obs_tab_page);
            this.main_tab_control.Controls.Add(this.spectator_tab_page);
            this.main_tab_control.Controls.Add(this.events_tab_page);
            this.main_tab_control.Location = new System.Drawing.Point(12, 12);
            this.main_tab_control.Name = "main_tab_control";
            this.main_tab_control.SelectedIndex = 0;
            this.main_tab_control.Size = new System.Drawing.Size(776, 650);
            this.main_tab_control.TabIndex = 3;
            // 
            // setup_tab_page
            // 
            this.setup_tab_page.Controls.Add(this.new_configuration_button);
            this.setup_tab_page.Controls.Add(this.configuration_save_button);
            this.setup_tab_page.Controls.Add(this.settings_group_box);
            this.setup_tab_page.Controls.Add(this.configuration_combo_box);
            this.setup_tab_page.Controls.Add(this.label1);
            this.setup_tab_page.Controls.Add(this.xemu_launch_button);
            this.setup_tab_page.Location = new System.Drawing.Point(4, 22);
            this.setup_tab_page.Name = "setup_tab_page";
            this.setup_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.setup_tab_page.Size = new System.Drawing.Size(768, 624);
            this.setup_tab_page.TabIndex = 2;
            this.setup_tab_page.Text = "Setup";
            this.setup_tab_page.UseVisualStyleBackColor = true;
            // 
            // new_configuration_button
            // 
            this.new_configuration_button.Location = new System.Drawing.Point(290, 10);
            this.new_configuration_button.Name = "new_configuration_button";
            this.new_configuration_button.Size = new System.Drawing.Size(69, 21);
            this.new_configuration_button.TabIndex = 26;
            this.new_configuration_button.Text = "New";
            this.new_configuration_button.UseVisualStyleBackColor = true;
            this.new_configuration_button.Click += new System.EventHandler(this.new_configuration_button_Click);
            // 
            // configuration_save_button
            // 
            this.configuration_save_button.Location = new System.Drawing.Point(215, 10);
            this.configuration_save_button.Name = "configuration_save_button";
            this.configuration_save_button.Size = new System.Drawing.Size(69, 21);
            this.configuration_save_button.TabIndex = 25;
            this.configuration_save_button.Text = "Save";
            this.configuration_save_button.UseVisualStyleBackColor = true;
            this.configuration_save_button.Click += new System.EventHandler(this.configuration_save_button_Click);
            //
            // settings_group_box
            //
            this.settings_group_box.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.settings_group_box.Controls.Add(this.websocket_bind_link_label);
            this.settings_group_box.Controls.Add(this.label11);
            this.settings_group_box.Controls.Add(this.label13);
            this.settings_group_box.Controls.Add(this.websocket_bind_port_text_box);
            this.settings_group_box.Controls.Add(this.label14);
            this.settings_group_box.Controls.Add(this.websocket_bind_text_box);
            this.settings_group_box.Controls.Add(this.label12);
            this.settings_group_box.Controls.Add(this.label5);
            this.settings_group_box.Controls.Add(this.xemu_port_text_box);
            this.settings_group_box.Controls.Add(this.label4);
            this.settings_group_box.Controls.Add(this.instance_name_text_box);
            this.settings_group_box.Controls.Add(this.label2);
            this.settings_group_box.Controls.Add(this.xemu_path_text_box);
            this.settings_group_box.Controls.Add(this.label3);
            this.settings_group_box.Controls.Add(this.groupBox1);
            this.settings_group_box.Controls.Add(this.xemu_browse_button);
            this.settings_group_box.Location = new System.Drawing.Point(6, 50);
            this.settings_group_box.Name = "settings_group_box";
            this.settings_group_box.Size = new System.Drawing.Size(756, 461);
            this.settings_group_box.TabIndex = 25;
            this.settings_group_box.TabStop = false;
            this.settings_group_box.Text = "Settings";
            // 
            // websocket_bind_link_label
            // 
            this.websocket_bind_link_label.AutoSize = true;
            this.websocket_bind_link_label.Location = new System.Drawing.Point(472, 104);
            this.websocket_bind_link_label.Name = "websocket_bind_link_label";
            this.websocket_bind_link_label.Size = new System.Drawing.Size(52, 13);
            this.websocket_bind_link_label.TabIndex = 35;
            this.websocket_bind_link_label.TabStop = true;
            this.websocket_bind_link_label.Text = "More Info";
            this.websocket_bind_link_label.LinkClicked += new System.Windows.Forms.LinkLabelLinkClickedEventHandler(this.websocket_bind_link_label_LinkClicked);
            // 
            // label11
            // 
            this.label11.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label11.AutoSize = true;
            this.label11.Location = new System.Drawing.Point(207, 104);
            this.label11.Name = "label11";
            this.label11.Size = new System.Drawing.Size(259, 13);
            this.label11.TabIndex = 34;
            this.label11.Text = "This is the listening address for the websocket server ";
            this.label11.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // label13
            // 
            this.label13.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label13.AutoSize = true;
            this.label13.Location = new System.Drawing.Point(206, 130);
            this.label13.Name = "label13";
            this.label13.Size = new System.Drawing.Size(205, 13);
            this.label13.TabIndex = 33;
            this.label13.Text = "This port must be unique per configuration";
            this.label13.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // websocket_bind_port_text_box
            // 
            this.websocket_bind_port_text_box.Location = new System.Drawing.Point(100, 127);
            this.websocket_bind_port_text_box.Name = "websocket_bind_port_text_box";
            this.websocket_bind_port_text_box.Size = new System.Drawing.Size(101, 20);
            this.websocket_bind_port_text_box.TabIndex = 31;
            this.websocket_bind_port_text_box.Text = "3333";
            // 
            // label14
            // 
            this.label14.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label14.AutoSize = true;
            this.label14.Location = new System.Drawing.Point(12, 130);
            this.label14.Name = "label14";
            this.label14.Size = new System.Drawing.Size(84, 13);
            this.label14.TabIndex = 32;
            this.label14.Text = "Websocket Port";
            this.label14.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // websocket_bind_text_box
            // 
            this.websocket_bind_text_box.Location = new System.Drawing.Point(100, 101);
            this.websocket_bind_text_box.Name = "websocket_bind_text_box";
            this.websocket_bind_text_box.Size = new System.Drawing.Size(101, 20);
            this.websocket_bind_text_box.TabIndex = 28;
            this.websocket_bind_text_box.Text = "127.0.0.1";
            // 
            // label12
            // 
            this.label12.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label12.AutoSize = true;
            this.label12.Location = new System.Drawing.Point(12, 104);
            this.label12.Name = "label12";
            this.label12.Size = new System.Drawing.Size(86, 13);
            this.label12.TabIndex = 29;
            this.label12.Text = "Websocket Bind";
            this.label12.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // label5
            // 
            this.label5.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label5.AutoSize = true;
            this.label5.Location = new System.Drawing.Point(206, 78);
            this.label5.Name = "label5";
            this.label5.Size = new System.Drawing.Size(205, 13);
            this.label5.TabIndex = 27;
            this.label5.Text = "This port must be unique per configuration";
            this.label5.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // xemu_port_text_box
            // 
            this.xemu_port_text_box.Location = new System.Drawing.Point(100, 75);
            this.xemu_port_text_box.Name = "xemu_port_text_box";
            this.xemu_port_text_box.Size = new System.Drawing.Size(101, 20);
            this.xemu_port_text_box.TabIndex = 3;
            this.xemu_port_text_box.Text = "4444";
            // 
            // label4
            // 
            this.label4.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label4.AutoSize = true;
            this.label4.Location = new System.Drawing.Point(12, 78);
            this.label4.Name = "label4";
            this.label4.Size = new System.Drawing.Size(56, 13);
            this.label4.TabIndex = 26;
            this.label4.Text = "Xemu Port";
            this.label4.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // instance_name_text_box
            // 
            this.instance_name_text_box.Location = new System.Drawing.Point(100, 23);
            this.instance_name_text_box.Name = "instance_name_text_box";
            this.instance_name_text_box.Size = new System.Drawing.Size(361, 20);
            this.instance_name_text_box.TabIndex = 1;
            // 
            // label2
            // 
            this.label2.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label2.AutoSize = true;
            this.label2.Location = new System.Drawing.Point(12, 26);
            this.label2.Name = "label2";
            this.label2.Size = new System.Drawing.Size(82, 13);
            this.label2.TabIndex = 24;
            this.label2.Text = "Instance Name:";
            this.label2.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // xemu_path_text_box
            // 
            this.xemu_path_text_box.Location = new System.Drawing.Point(100, 49);
            this.xemu_path_text_box.Name = "xemu_path_text_box";
            this.xemu_path_text_box.Size = new System.Drawing.Size(361, 20);
            this.xemu_path_text_box.TabIndex = 2;
            this.xemu_path_text_box.Text = "";
            // 
            // label3
            // 
            this.label3.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label3.AutoSize = true;
            this.label3.Location = new System.Drawing.Point(12, 52);
            this.label3.Name = "label3";
            this.label3.Size = new System.Drawing.Size(61, 13);
            this.label3.TabIndex = 18;
            this.label3.Text = "Xemu path:";
            this.label3.TextAlign = System.Drawing.ContentAlignment.TopRight;
            // 
            // groupBox1
            // 
            this.groupBox1.Controls.Add(this.disable_rendering_check_box);
            this.groupBox1.Controls.Add(this.profile_disabled_check_box);
            this.groupBox1.Location = new System.Drawing.Point(6, 175);
            this.groupBox1.Name = "groupBox1";
            this.groupBox1.Size = new System.Drawing.Size(744, 72);
            this.groupBox1.TabIndex = 16;
            this.groupBox1.TabStop = false;
            this.groupBox1.Text = "Options";
            // 
            // disable_rendering_check_box
            // 
            this.disable_rendering_check_box.AutoSize = true;
            this.disable_rendering_check_box.Location = new System.Drawing.Point(89, 19);
            this.disable_rendering_check_box.Name = "disable_rendering_check_box";
            this.disable_rendering_check_box.Size = new System.Drawing.Size(106, 17);
            this.disable_rendering_check_box.TabIndex = 1;
            this.disable_rendering_check_box.Text = "Disable Rendering";
            this.disable_rendering_check_box.UseVisualStyleBackColor = true;
            this.disable_rendering_check_box.Visible = false;
            this.disable_rendering_check_box.CheckedChanged += new System.EventHandler(this.disable_rendering_check_box_CheckedChanged);
            //
            // profile_disabled_check_box
            //
            this.profile_disabled_check_box.AutoSize = true;
            this.profile_disabled_check_box.Checked = true;
            this.profile_disabled_check_box.CheckState = System.Windows.Forms.CheckState.Checked;
            this.profile_disabled_check_box.Location = new System.Drawing.Point(6, 19);
            this.profile_disabled_check_box.Name = "profile_disabled_check_box";
            this.profile_disabled_check_box.Size = new System.Drawing.Size(77, 17);
            this.profile_disabled_check_box.TabIndex = 0;
            this.profile_disabled_check_box.Text = "Dedi Mode";
            this.profile_disabled_check_box.UseVisualStyleBackColor = true;
            this.profile_disabled_check_box.CheckedChanged += new System.EventHandler(this.profile_disabled_check_box_CheckedChanged);
            // 
            // xemu_browse_button
            // 
            this.xemu_browse_button.Location = new System.Drawing.Point(467, 48);
            this.xemu_browse_button.Name = "xemu_browse_button";
            this.xemu_browse_button.Size = new System.Drawing.Size(69, 21);
            this.xemu_browse_button.TabIndex = 19;
            this.xemu_browse_button.Text = "Browse";
            this.xemu_browse_button.UseVisualStyleBackColor = true;
            this.xemu_browse_button.Click += new System.EventHandler(this.xemu_browse_button_Click);
            // 
            // configuration_combo_box
            // 
            this.configuration_combo_box.FormattingEnabled = true;
            this.configuration_combo_box.Location = new System.Drawing.Point(95, 10);
            this.configuration_combo_box.Name = "configuration_combo_box";
            this.configuration_combo_box.Size = new System.Drawing.Size(114, 21);
            this.configuration_combo_box.TabIndex = 22;
            this.configuration_combo_box.SelectedIndexChanged += new System.EventHandler(this.configuration_combo_box_SelectedIndexChanged);
            // 
            // label1
            // 
            this.label1.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.label1.AutoSize = true;
            this.label1.Location = new System.Drawing.Point(9, 13);
            this.label1.Name = "label1";
            this.label1.Size = new System.Drawing.Size(72, 13);
            this.label1.TabIndex = 21;
            this.label1.Text = "Configuration:";
            this.label1.TextAlign = System.Drawing.ContentAlignment.TopRight;
            //
            // xemu_launch_button
            //
            this.xemu_launch_button.Anchor = ((System.Windows.Forms.AnchorStyles)(((System.Windows.Forms.AnchorStyles.Bottom | System.Windows.Forms.AnchorStyles.Left) | System.Windows.Forms.AnchorStyles.Right)));
            this.xemu_launch_button.Location = new System.Drawing.Point(12, 517);
            this.xemu_launch_button.Name = "xemu_launch_button";
            this.xemu_launch_button.Size = new System.Drawing.Size(750, 101);
            this.xemu_launch_button.TabIndex = 20;
            this.xemu_launch_button.Text = "Launch";
            this.xemu_launch_button.UseVisualStyleBackColor = true;
            this.xemu_launch_button.Click += new System.EventHandler(this.xemu_launch_button_Click);
            //
            // players_tab_page
            // 
            this.players_tab_page.Controls.Add(this.players_table);
            this.players_tab_page.Location = new System.Drawing.Point(4, 22);
            this.players_tab_page.Name = "players_tab_page";
            this.players_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.players_tab_page.Size = new System.Drawing.Size(768, 624);
            this.players_tab_page.TabIndex = 0;
            this.players_tab_page.Text = "Players";
            this.players_tab_page.UseVisualStyleBackColor = true;
            //
            // players_table
            //
            this.players_table.AllowUserToAddRows = false;
            this.players_table.AllowUserToDeleteRows = false;
            this.players_table.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.players_table.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.players_table.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.column_player_emblem,
            this.column_player_name,
            this.column_player_team,
            this.column_player_score,
            this.column_player_kills,
            this.column_player_deaths,
            this.column_player_assists,
            this.column_kda});
            this.players_table.Location = new System.Drawing.Point(6, 6);
            this.players_table.Name = "players_table";
            this.players_table.ReadOnly = true;
            this.players_table.Size = new System.Drawing.Size(756, 599);
            this.players_table.TabIndex = 0;
            //
            // column_player_emblem
            //
            this.column_player_emblem.HeaderText = "Emblem";
            this.column_player_emblem.Name = "column_player_emblem";
            this.column_player_emblem.ReadOnly = true;
            this.column_player_emblem.Width = 44;
            this.column_player_emblem.ImageLayout = System.Windows.Forms.DataGridViewImageCellLayout.Zoom;
            //
            // column_player_name
            //
            this.column_player_name.HeaderText = "Player Name";
            this.column_player_name.Name = "column_player_name";
            this.column_player_name.ReadOnly = true;
            this.column_player_name.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // column_player_team
            // 
            this.column_player_team.HeaderText = "Team";
            this.column_player_team.Name = "column_player_team";
            this.column_player_team.ReadOnly = true;
            // 
            // column_player_score
            // 
            this.column_player_score.HeaderText = "Score";
            this.column_player_score.Name = "column_player_score";
            this.column_player_score.ReadOnly = true;
            // 
            // column_player_kills
            // 
            this.column_player_kills.HeaderText = "Kills";
            this.column_player_kills.Name = "column_player_kills";
            this.column_player_kills.ReadOnly = true;
            this.column_player_kills.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // column_player_deaths
            // 
            this.column_player_deaths.HeaderText = "Deaths";
            this.column_player_deaths.Name = "column_player_deaths";
            this.column_player_deaths.ReadOnly = true;
            this.column_player_deaths.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // column_player_assists
            // 
            this.column_player_assists.HeaderText = "Assists";
            this.column_player_assists.Name = "column_player_assists";
            this.column_player_assists.ReadOnly = true;
            this.column_player_assists.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            //
            // column_kda
            //
            this.column_kda.HeaderText = "KDA";
            this.column_kda.Name = "column_kda";
            this.column_kda.ReadOnly = true;
            this.column_kda.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            //
            // identity_tab_page
            //
            this.identity_tab_page.Controls.Add(this.identity_table);
            this.identity_tab_page.Location = new System.Drawing.Point(4, 22);
            this.identity_tab_page.Name = "identity_tab_page";
            this.identity_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.identity_tab_page.Size = new System.Drawing.Size(768, 624);
            this.identity_tab_page.TabIndex = 7;
            this.identity_tab_page.Text = "Identity";
            this.identity_tab_page.UseVisualStyleBackColor = true;
            //
            // identity_table
            //
            this.identity_table.AllowUserToAddRows = false;
            this.identity_table.AllowUserToDeleteRows = false;
            this.identity_table.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.identity_table.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.identity_table.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.column_identity_name,
            this.column_identity_xuid,
            this.column_identity_machine});
            this.identity_table.Location = new System.Drawing.Point(6, 6);
            this.identity_table.Name = "identity_table";
            this.identity_table.ReadOnly = true;
            this.identity_table.Size = new System.Drawing.Size(756, 599);
            this.identity_table.TabIndex = 0;
            this.identity_table.CellClick += new System.Windows.Forms.DataGridViewCellEventHandler(this.identity_table_CellClick);
            //
            // column_identity_name
            //
            this.column_identity_name.HeaderText = "Player Name";
            this.column_identity_name.Name = "column_identity_name";
            this.column_identity_name.ReadOnly = true;
            this.column_identity_name.Width = 150;
            //
            // column_identity_xuid
            //
            this.column_identity_xuid.HeaderText = "Xbox Identifier";
            this.column_identity_xuid.Name = "column_identity_xuid";
            this.column_identity_xuid.ReadOnly = true;
            this.column_identity_xuid.Width = 200;
            //
            // column_identity_machine
            //
            this.column_identity_machine.HeaderText = "Machine Identifier";
            this.column_identity_machine.Name = "column_identity_machine";
            this.column_identity_machine.ReadOnly = true;
            this.column_identity_machine.Width = 200;
            //
            // weapon_stats_tab
            // 
            this.weapon_stats_tab.Controls.Add(this.weapon_player_select);
            this.weapon_stats_tab.Controls.Add(this.weapon_stat_table);
            this.weapon_stats_tab.Location = new System.Drawing.Point(4, 22);
            this.weapon_stats_tab.Name = "weapon_stats_tab";
            this.weapon_stats_tab.Padding = new System.Windows.Forms.Padding(3);
            this.weapon_stats_tab.Size = new System.Drawing.Size(768, 624);
            this.weapon_stats_tab.TabIndex = 1;
            this.weapon_stats_tab.Text = "Weapon Stats";
            this.weapon_stats_tab.UseVisualStyleBackColor = true;
            // 
            // weapon_player_select
            // 
            this.weapon_player_select.FormattingEnabled = true;
            this.weapon_player_select.Location = new System.Drawing.Point(6, 6);
            this.weapon_player_select.Name = "weapon_player_select";
            this.weapon_player_select.Size = new System.Drawing.Size(121, 21);
            this.weapon_player_select.TabIndex = 1;
            //
            // weapon_stat_table
            //
            this.weapon_stat_table.AllowUserToAddRows = false;
            this.weapon_stat_table.AllowUserToDeleteRows = false;
            this.weapon_stat_table.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.weapon_stat_table.CausesValidation = false;
            this.weapon_stat_table.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.weapon_stat_table.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.weapon_name_coluimn,
            this.weapon_kills_column,
            this.weapon_headshot_column,
            this.weapon_deaths_column,
            this.weapon_suicide_column,
            this.weapon_shots_fired_column,
            this.weapon_shots_hit_column});
            this.weapon_stat_table.EditMode = System.Windows.Forms.DataGridViewEditMode.EditProgrammatically;
            this.weapon_stat_table.Location = new System.Drawing.Point(6, 33);
            this.weapon_stat_table.MultiSelect = false;
            this.weapon_stat_table.Name = "weapon_stat_table";
            this.weapon_stat_table.ReadOnly = true;
            this.weapon_stat_table.SelectionMode = System.Windows.Forms.DataGridViewSelectionMode.CellSelect;
            this.weapon_stat_table.Size = new System.Drawing.Size(756, 572);
            this.weapon_stat_table.TabIndex = 0;
            // 
            // weapon_name_coluimn
            // 
            this.weapon_name_coluimn.HeaderText = "Weapon";
            this.weapon_name_coluimn.Name = "weapon_name_coluimn";
            this.weapon_name_coluimn.ReadOnly = true;
            this.weapon_name_coluimn.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_kills_column
            // 
            this.weapon_kills_column.HeaderText = "Kills";
            this.weapon_kills_column.Name = "weapon_kills_column";
            this.weapon_kills_column.ReadOnly = true;
            this.weapon_kills_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_headshot_column
            // 
            this.weapon_headshot_column.HeaderText = "Headshot Kills";
            this.weapon_headshot_column.Name = "weapon_headshot_column";
            this.weapon_headshot_column.ReadOnly = true;
            this.weapon_headshot_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_deaths_column
            // 
            this.weapon_deaths_column.HeaderText = "Deaths";
            this.weapon_deaths_column.Name = "weapon_deaths_column";
            this.weapon_deaths_column.ReadOnly = true;
            this.weapon_deaths_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_suicide_column
            // 
            this.weapon_suicide_column.HeaderText = "Suicides";
            this.weapon_suicide_column.Name = "weapon_suicide_column";
            this.weapon_suicide_column.ReadOnly = true;
            this.weapon_suicide_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_shots_fired_column
            // 
            this.weapon_shots_fired_column.HeaderText = "Shots Fired";
            this.weapon_shots_fired_column.Name = "weapon_shots_fired_column";
            this.weapon_shots_fired_column.ReadOnly = true;
            this.weapon_shots_fired_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // weapon_shots_hit_column
            // 
            this.weapon_shots_hit_column.HeaderText = "Shots Hit";
            this.weapon_shots_hit_column.Name = "weapon_shots_hit_column";
            this.weapon_shots_hit_column.ReadOnly = true;
            this.weapon_shots_hit_column.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // 
            // debug_tab
            // 
            this.debug_tab.Controls.Add(this.dump_stats_to_binary_button);
            this.debug_tab.Controls.Add(this.debug_table);
            this.debug_tab.Location = new System.Drawing.Point(4, 22);
            this.debug_tab.Name = "debug_tab";
            this.debug_tab.Padding = new System.Windows.Forms.Padding(3);
            this.debug_tab.Size = new System.Drawing.Size(768, 624);
            this.debug_tab.TabIndex = 3;
            this.debug_tab.Text = "Debug";
            this.debug_tab.UseVisualStyleBackColor = true;
            // 
            // dump_stats_to_binary_button
            // 
            this.dump_stats_to_binary_button.Location = new System.Drawing.Point(6, 537);
            this.dump_stats_to_binary_button.Name = "dump_stats_to_binary_button";
            this.dump_stats_to_binary_button.Size = new System.Drawing.Size(69, 21);
            this.dump_stats_to_binary_button.TabIndex = 21;
            this.dump_stats_to_binary_button.Text = "dump";
            this.dump_stats_to_binary_button.UseVisualStyleBackColor = true;
            this.dump_stats_to_binary_button.Click += new System.EventHandler(this.dump_stats_to_binary_button_Click);
            // 
            // debug_table
            // 
            this.debug_table.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.debug_table.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.asdf_1,
            this.debug_index_column,
            this.asdf_2,
            this.asdf_3,
            this.asdf_4});
            this.debug_table.Location = new System.Drawing.Point(3, 6);
            this.debug_table.Name = "debug_table";
            this.debug_table.Size = new System.Drawing.Size(756, 525);
            this.debug_table.TabIndex = 0;
            // 
            // asdf_1
            // 
            this.asdf_1.HeaderText = "Name";
            this.asdf_1.Name = "asdf_1";
            // 
            // debug_index_column
            // 
            this.debug_index_column.HeaderText = "Player Index";
            this.debug_index_column.Name = "debug_index_column";
            // 
            // asdf_2
            // 
            this.asdf_2.HeaderText = "Game Address";
            this.asdf_2.Name = "asdf_2";
            // 
            // asdf_3
            // 
            this.asdf_3.HeaderText = "Medal Address";
            this.asdf_3.Name = "asdf_3";
            // 
            // asdf_4
            // 
            this.asdf_4.HeaderText = "Weapon Address";
            this.asdf_4.Name = "asdf_4";
            // 
            // obs_tab_page
            // 
            this.obs_tab_page.Controls.Add(this.label10);
            this.obs_tab_page.Controls.Add(this.obs_kills_source_text_box);
            this.obs_tab_page.Controls.Add(this.label9);
            this.obs_tab_page.Controls.Add(this.obs_accuracy_source_text_box);
            this.obs_tab_page.Controls.Add(this.groupBox3);
            this.obs_tab_page.Controls.Add(this.groupBox2);
            this.obs_tab_page.Location = new System.Drawing.Point(4, 22);
            this.obs_tab_page.Name = "obs_tab_page";
            this.obs_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.obs_tab_page.Size = new System.Drawing.Size(768, 624);
            this.obs_tab_page.TabIndex = 4;
            this.obs_tab_page.Text = "OBS Configuration";
            this.obs_tab_page.UseVisualStyleBackColor = true;
            // 
            // label10
            // 
            this.label10.AutoSize = true;
            this.label10.Location = new System.Drawing.Point(266, 105);
            this.label10.Name = "label10";
            this.label10.Size = new System.Drawing.Size(93, 13);
            this.label10.TabIndex = 10;
            this.label10.Text = "Kills Source Name";
            // 
            // obs_kills_source_text_box
            // 
            this.obs_kills_source_text_box.Location = new System.Drawing.Point(392, 102);
            this.obs_kills_source_text_box.Name = "obs_kills_source_text_box";
            this.obs_kills_source_text_box.Size = new System.Drawing.Size(100, 20);
            this.obs_kills_source_text_box.TabIndex = 9;
            this.obs_kills_source_text_box.Text = "kills";
            // 
            // label9
            // 
            this.label9.AutoSize = true;
            this.label9.Location = new System.Drawing.Point(266, 79);
            this.label9.Name = "label9";
            this.label9.Size = new System.Drawing.Size(120, 13);
            this.label9.TabIndex = 8;
            this.label9.Text = "Accuracy Source Name";
            // 
            // obs_accuracy_source_text_box
            // 
            this.obs_accuracy_source_text_box.Location = new System.Drawing.Point(392, 76);
            this.obs_accuracy_source_text_box.Name = "obs_accuracy_source_text_box";
            this.obs_accuracy_source_text_box.Size = new System.Drawing.Size(100, 20);
            this.obs_accuracy_source_text_box.TabIndex = 5;
            this.obs_accuracy_source_text_box.Text = "accuracy";
            // 
            // groupBox3
            // 
            this.groupBox3.Controls.Add(this.obs_scene_link_refresh_players_button);
            this.groupBox3.Controls.Add(this.button1);
            this.groupBox3.Controls.Add(this.obs_scene_link_table);
            this.groupBox3.Location = new System.Drawing.Point(6, 60);
            this.groupBox3.Name = "groupBox3";
            this.groupBox3.Size = new System.Drawing.Size(247, 250);
            this.groupBox3.TabIndex = 1;
            this.groupBox3.TabStop = false;
            this.groupBox3.Text = "Scene Linking";
            // 
            // obs_scene_link_refresh_players_button
            // 
            this.obs_scene_link_refresh_players_button.Location = new System.Drawing.Point(109, 224);
            this.obs_scene_link_refresh_players_button.Name = "obs_scene_link_refresh_players_button";
            this.obs_scene_link_refresh_players_button.Size = new System.Drawing.Size(91, 20);
            this.obs_scene_link_refresh_players_button.TabIndex = 9;
            this.obs_scene_link_refresh_players_button.Text = "Refresh Players";
            this.obs_scene_link_refresh_players_button.UseVisualStyleBackColor = true;
            this.obs_scene_link_refresh_players_button.Click += new System.EventHandler(this.obs_scene_link_refresh_players_button_Click);
            // 
            // button1
            // 
            this.button1.Location = new System.Drawing.Point(9, 224);
            this.button1.Name = "button1";
            this.button1.Size = new System.Drawing.Size(94, 20);
            this.button1.TabIndex = 8;
            this.button1.Text = "Refresh Scenes";
            this.button1.UseVisualStyleBackColor = true;
            // 
            // obs_scene_link_table
            // 
            this.obs_scene_link_table.AllowUserToAddRows = false;
            this.obs_scene_link_table.AllowUserToDeleteRows = false;
            this.obs_scene_link_table.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            this.obs_scene_link_table.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] {
            this.obs_scene_player_scene_column,
            this.obs_scene_player_name_column});
            this.obs_scene_link_table.Location = new System.Drawing.Point(3, 16);
            this.obs_scene_link_table.Name = "obs_scene_link_table";
            this.obs_scene_link_table.Size = new System.Drawing.Size(244, 202);
            this.obs_scene_link_table.TabIndex = 0;
            // 
            // obs_scene_player_scene_column
            // 
            this.obs_scene_player_scene_column.HeaderText = "Scene";
            this.obs_scene_player_scene_column.Name = "obs_scene_player_scene_column";
            // 
            // obs_scene_player_name_column
            // 
            this.obs_scene_player_name_column.HeaderText = "Player Name";
            this.obs_scene_player_name_column.Name = "obs_scene_player_name_column";
            // 
            // groupBox2
            // 
            this.groupBox2.Controls.Add(this.obs_status_label);
            this.groupBox2.Controls.Add(this.obs_connect_button);
            this.groupBox2.Controls.Add(this.label8);
            this.groupBox2.Controls.Add(this.obs_password_text_box);
            this.groupBox2.Controls.Add(this.label7);
            this.groupBox2.Controls.Add(this.obs_port_text_box);
            this.groupBox2.Controls.Add(this.label6);
            this.groupBox2.Controls.Add(this.obs_host_text_box);
            this.groupBox2.Location = new System.Drawing.Point(6, 6);
            this.groupBox2.Name = "groupBox2";
            this.groupBox2.Size = new System.Drawing.Size(756, 48);
            this.groupBox2.TabIndex = 0;
            this.groupBox2.TabStop = false;
            this.groupBox2.Text = "Connection Settings";
            // 
            // obs_status_label
            // 
            this.obs_status_label.AutoSize = true;
            this.obs_status_label.Location = new System.Drawing.Point(519, 23);
            this.obs_status_label.Name = "obs_status_label";
            this.obs_status_label.Size = new System.Drawing.Size(79, 13);
            this.obs_status_label.TabIndex = 7;
            this.obs_status_label.Text = "Not Connected";
            // 
            // obs_connect_button
            // 
            this.obs_connect_button.Location = new System.Drawing.Point(438, 19);
            this.obs_connect_button.Name = "obs_connect_button";
            this.obs_connect_button.Size = new System.Drawing.Size(75, 20);
            this.obs_connect_button.TabIndex = 6;
            this.obs_connect_button.Text = "Connect";
            this.obs_connect_button.UseVisualStyleBackColor = true;
            this.obs_connect_button.Click += new System.EventHandler(this.obs_connect_button_Click);
            // 
            // label8
            // 
            this.label8.AutoSize = true;
            this.label8.Location = new System.Drawing.Point(273, 22);
            this.label8.Name = "label8";
            this.label8.Size = new System.Drawing.Size(53, 13);
            this.label8.TabIndex = 5;
            this.label8.Text = "Password";
            // 
            // obs_password_text_box
            // 
            this.obs_password_text_box.Location = new System.Drawing.Point(332, 19);
            this.obs_password_text_box.Name = "obs_password_text_box";
            this.obs_password_text_box.Size = new System.Drawing.Size(100, 20);
            this.obs_password_text_box.TabIndex = 4;
            // 
            // label7
            // 
            this.label7.AutoSize = true;
            this.label7.Location = new System.Drawing.Point(135, 22);
            this.label7.Name = "label7";
            this.label7.Size = new System.Drawing.Size(26, 13);
            this.label7.TabIndex = 3;
            this.label7.Text = "Port";
            // 
            // obs_port_text_box
            // 
            this.obs_port_text_box.Location = new System.Drawing.Point(167, 19);
            this.obs_port_text_box.Name = "obs_port_text_box";
            this.obs_port_text_box.Size = new System.Drawing.Size(100, 20);
            this.obs_port_text_box.TabIndex = 2;
            // 
            // label6
            // 
            this.label6.AutoSize = true;
            this.label6.Location = new System.Drawing.Point(6, 22);
            this.label6.Name = "label6";
            this.label6.Size = new System.Drawing.Size(17, 13);
            this.label6.TabIndex = 1;
            this.label6.Text = "IP";
            // 
            // obs_host_text_box
            // 
            this.obs_host_text_box.Location = new System.Drawing.Point(29, 19);
            this.obs_host_text_box.Name = "obs_host_text_box";
            this.obs_host_text_box.Size = new System.Drawing.Size(100, 20);
            this.obs_host_text_box.TabIndex = 0;
            // 
            // main_timer
            // 
            this.main_timer.Enabled = true;
            this.main_timer.Tick += new System.EventHandler(this.main_timer_Tick);
            // 
            // statusStrip1
            // 
            this.statusStrip1.Items.AddRange(new System.Windows.Forms.ToolStripItem[] {
            this.hook_status_label,
            this.life_cycle_status_label,
            this.variant_status_label,
            this.game_type_status_label,
            this.map_status_label});
            this.statusStrip1.Location = new System.Drawing.Point(0, 665);
            this.statusStrip1.Name = "statusStrip1";
            this.statusStrip1.RenderMode = System.Windows.Forms.ToolStripRenderMode.Professional;
            this.statusStrip1.Size = new System.Drawing.Size(800, 22);
            this.statusStrip1.SizingGrip = false;
            this.statusStrip1.TabIndex = 5;
            this.statusStrip1.Text = "statusStrip1";
            //
            // hook_status_label
            //
            this.hook_status_label.Name = "hook_status_label";
            this.hook_status_label.Size = new System.Drawing.Size(42, 17);
            this.hook_status_label.Text = "Ready";
            //
            // life_cycle_status_label
            //
            this.life_cycle_status_label.Name = "life_cycle_status_label";
            this.life_cycle_status_label.Size = new System.Drawing.Size(61, 17);
            this.life_cycle_status_label.Text = "Life Cycle:";
            // 
            // variant_status_label
            // 
            this.variant_status_label.Name = "variant_status_label";
            this.variant_status_label.Size = new System.Drawing.Size(46, 17);
            this.variant_status_label.Text = "Variant:";
            // 
            // game_type_status_label
            // 
            this.game_type_status_label.Name = "game_type_status_label";
            this.game_type_status_label.Size = new System.Drawing.Size(68, 17);
            this.game_type_status_label.Text = "Game Type:";
            // 
            // map_status_label
            // 
            this.map_status_label.Name = "map_status_label";
            this.map_status_label.Size = new System.Drawing.Size(34, 17);
            this.map_status_label.Text = "Map:";
            // 
            // events_tab_page
            // 
            this.events_tab_page.Controls.Add(this.game_events_text_box);
            this.events_tab_page.Location = new System.Drawing.Point(4, 22);
            this.events_tab_page.Name = "events_tab_page";
            this.events_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.events_tab_page.Size = new System.Drawing.Size(768, 624);
            this.events_tab_page.TabIndex = 5;
            this.events_tab_page.Text = "Game Events";
            this.events_tab_page.UseVisualStyleBackColor = true;
            //
            // game_events_text_box
            //
            this.game_events_text_box.Dock = System.Windows.Forms.DockStyle.Fill;
            this.game_events_text_box.Location = new System.Drawing.Point(3, 3);
            this.game_events_text_box.Name = "game_events_text_box";
            this.game_events_text_box.Size = new System.Drawing.Size(762, 618);
            this.game_events_text_box.TabIndex = 0;
            this.game_events_text_box.Text = "";
            //
            // spectator_tab_page
            //
            this.spectator_tab_page.Controls.Add(this.spectator_telemetry_text_box);
            this.spectator_tab_page.Controls.Add(this.spectator_settings_group_box);
            this.spectator_tab_page.Controls.Add(this.spectator_status_label);
            this.spectator_tab_page.Controls.Add(this.spectator_clients_label);
            this.spectator_tab_page.Location = new System.Drawing.Point(4, 22);
            this.spectator_tab_page.Name = "spectator_tab_page";
            this.spectator_tab_page.Padding = new System.Windows.Forms.Padding(3);
            this.spectator_tab_page.Size = new System.Drawing.Size(768, 624);
            this.spectator_tab_page.TabIndex = 8;
            this.spectator_tab_page.Text = "Spectator Mode";
            this.spectator_tab_page.UseVisualStyleBackColor = true;
            //
            // spectator_settings_group_box
            //
            this.spectator_settings_group_box.Controls.Add(this.spectator_ip_label);
            this.spectator_settings_group_box.Controls.Add(this.spectator_ip_text_box);
            this.spectator_settings_group_box.Controls.Add(this.spectator_port_label);
            this.spectator_settings_group_box.Controls.Add(this.spectator_port_text_box);
            this.spectator_settings_group_box.Controls.Add(this.spectator_start_button);
            this.spectator_settings_group_box.Location = new System.Drawing.Point(6, 6);
            this.spectator_settings_group_box.Name = "spectator_settings_group_box";
            this.spectator_settings_group_box.Size = new System.Drawing.Size(400, 100);
            this.spectator_settings_group_box.TabIndex = 0;
            this.spectator_settings_group_box.TabStop = false;
            this.spectator_settings_group_box.Text = "UDP Stream Settings";
            //
            // spectator_ip_label
            //
            this.spectator_ip_label.AutoSize = true;
            this.spectator_ip_label.Location = new System.Drawing.Point(6, 25);
            this.spectator_ip_label.Name = "spectator_ip_label";
            this.spectator_ip_label.Size = new System.Drawing.Size(45, 13);
            this.spectator_ip_label.TabIndex = 0;
            this.spectator_ip_label.Text = "Target IP:";
            //
            // spectator_ip_text_box
            //
            this.spectator_ip_text_box.Location = new System.Drawing.Point(70, 22);
            this.spectator_ip_text_box.Name = "spectator_ip_text_box";
            this.spectator_ip_text_box.Size = new System.Drawing.Size(120, 20);
            this.spectator_ip_text_box.TabIndex = 1;
            this.spectator_ip_text_box.Text = "127.0.0.1";
            //
            // spectator_port_label
            //
            this.spectator_port_label.AutoSize = true;
            this.spectator_port_label.Location = new System.Drawing.Point(6, 51);
            this.spectator_port_label.Name = "spectator_port_label";
            this.spectator_port_label.Size = new System.Drawing.Size(29, 13);
            this.spectator_port_label.TabIndex = 2;
            this.spectator_port_label.Text = "Port:";
            //
            // spectator_port_text_box
            //
            this.spectator_port_text_box.Location = new System.Drawing.Point(70, 48);
            this.spectator_port_text_box.Name = "spectator_port_text_box";
            this.spectator_port_text_box.Size = new System.Drawing.Size(120, 20);
            this.spectator_port_text_box.TabIndex = 3;
            this.spectator_port_text_box.Text = "2222";
            //
            // spectator_start_button
            //
            this.spectator_start_button.Location = new System.Drawing.Point(210, 22);
            this.spectator_start_button.Name = "spectator_start_button";
            this.spectator_start_button.Size = new System.Drawing.Size(180, 46);
            this.spectator_start_button.TabIndex = 4;
            this.spectator_start_button.Text = "Start Streaming";
            this.spectator_start_button.UseVisualStyleBackColor = true;
            this.spectator_start_button.Click += new System.EventHandler(this.spectator_start_button_Click);
            //
            // spectator_status_label
            //
            this.spectator_status_label.AutoSize = true;
            this.spectator_status_label.Location = new System.Drawing.Point(6, 120);
            this.spectator_status_label.Name = "spectator_status_label";
            this.spectator_status_label.Size = new System.Drawing.Size(74, 13);
            this.spectator_status_label.TabIndex = 1;
            this.spectator_status_label.Text = "Status: Stopped";
            //
            // spectator_clients_label
            //
            this.spectator_clients_label.AutoSize = true;
            this.spectator_clients_label.Location = new System.Drawing.Point(6, 140);
            this.spectator_clients_label.Name = "spectator_clients_label";
            this.spectator_clients_label.Size = new System.Drawing.Size(107, 13);
            this.spectator_clients_label.TabIndex = 2;
            this.spectator_clients_label.Text = "Connected Clients: 0";
            //
            // spectator_telemetry_text_box
            //
            this.spectator_telemetry_text_box.Anchor = ((System.Windows.Forms.AnchorStyles)((((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Bottom)
            | System.Windows.Forms.AnchorStyles.Left)
            | System.Windows.Forms.AnchorStyles.Right)));
            this.spectator_telemetry_text_box.Font = new System.Drawing.Font("Consolas", 8.25F, System.Drawing.FontStyle.Regular, System.Drawing.GraphicsUnit.Point, ((byte)(0)));
            this.spectator_telemetry_text_box.Location = new System.Drawing.Point(6, 165);
            this.spectator_telemetry_text_box.Multiline = true;
            this.spectator_telemetry_text_box.Name = "spectator_telemetry_text_box";
            this.spectator_telemetry_text_box.ReadOnly = true;
            this.spectator_telemetry_text_box.ScrollBars = System.Windows.Forms.ScrollBars.Vertical;
            this.spectator_telemetry_text_box.Size = new System.Drawing.Size(756, 453);
            this.spectator_telemetry_text_box.TabIndex = 3;
            this.spectator_telemetry_text_box.WordWrap = true;
            //
            // Form1
            // 
            this.AutoScaleDimensions = new System.Drawing.SizeF(6F, 13F);
            this.AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font;
            this.ClientSize = new System.Drawing.Size(800, 687);
            this.Controls.Add(this.theme_toggle_button);
            this.Controls.Add(this.statusStrip1);
            this.Controls.Add(this.main_tab_control);
            this.FormBorderStyle = System.Windows.Forms.FormBorderStyle.Sizable;
            //
            // theme_toggle_button
            //
            this.theme_toggle_button.Anchor = ((System.Windows.Forms.AnchorStyles)((System.Windows.Forms.AnchorStyles.Top | System.Windows.Forms.AnchorStyles.Right)));
            this.theme_toggle_button.FlatAppearance.BorderSize = 0;
            this.theme_toggle_button.FlatStyle = System.Windows.Forms.FlatStyle.Flat;
            this.theme_toggle_button.Font = new System.Drawing.Font("Segoe UI", 14F);
            this.theme_toggle_button.Location = new System.Drawing.Point(760, 2);
            this.theme_toggle_button.Name = "theme_toggle_button";
            this.theme_toggle_button.Size = new System.Drawing.Size(36, 32);
            this.theme_toggle_button.TabIndex = 100;
            this.theme_toggle_button.Text = "☀";
            this.theme_toggle_button.UseVisualStyleBackColor = true;
            this.theme_toggle_button.Click += new System.EventHandler(this.theme_toggle_button_Click);
            this.Name = "Form1";
            this.Text = "HaloCaster";
            this.FormClosing += new System.Windows.Forms.FormClosingEventHandler(this.Form1_FormClosing);
            this.main_tab_control.ResumeLayout(false);
            this.setup_tab_page.ResumeLayout(false);
            this.setup_tab_page.PerformLayout();
            this.settings_group_box.ResumeLayout(false);
            this.settings_group_box.PerformLayout();
            this.groupBox1.ResumeLayout(false);
            this.groupBox1.PerformLayout();
            this.players_tab_page.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.players_table)).EndInit();
            this.identity_tab_page.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.identity_table)).EndInit();
            this.weapon_stats_tab.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.weapon_stat_table)).EndInit();
            this.debug_tab.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.debug_table)).EndInit();
            this.obs_tab_page.ResumeLayout(false);
            this.obs_tab_page.PerformLayout();
            this.groupBox3.ResumeLayout(false);
            ((System.ComponentModel.ISupportInitialize)(this.obs_scene_link_table)).EndInit();
            this.groupBox2.ResumeLayout(false);
            this.groupBox2.PerformLayout();
            this.statusStrip1.ResumeLayout(false);
            this.statusStrip1.PerformLayout();
            this.events_tab_page.ResumeLayout(false);
            this.spectator_tab_page.ResumeLayout(false);
            this.spectator_tab_page.PerformLayout();
            this.spectator_settings_group_box.ResumeLayout(false);
            this.spectator_settings_group_box.PerformLayout();
            this.ResumeLayout(false);
            this.PerformLayout();

        }

        #endregion
        private System.Windows.Forms.TabControl main_tab_control;
        private System.Windows.Forms.TabPage players_tab_page;
        private System.Windows.Forms.TabPage identity_tab_page;
        private System.Windows.Forms.DataGridView identity_table;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_identity_name;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_identity_xuid;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_identity_machine;
        private System.Windows.Forms.Timer main_timer;
        private System.Windows.Forms.DataGridView players_table;
        private System.Windows.Forms.TabPage weapon_stats_tab;
        private System.Windows.Forms.DataGridView weapon_stat_table;
        private System.Windows.Forms.ComboBox weapon_player_select;
        private System.Windows.Forms.TabPage setup_tab_page;
        private System.Windows.Forms.StatusStrip statusStrip1;
        private System.Windows.Forms.ToolStripStatusLabel life_cycle_status_label;
        private System.Windows.Forms.ToolStripStatusLabel variant_status_label;
        private System.Windows.Forms.ToolStripStatusLabel game_type_status_label;
        private System.Windows.Forms.ToolStripStatusLabel map_status_label;
        private System.Windows.Forms.ToolStripStatusLabel hook_status_label;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_name_coluimn;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_kills_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_headshot_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_deaths_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_suicide_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_shots_fired_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn weapon_shots_hit_column;
        private System.Windows.Forms.TabPage debug_tab;
        private System.Windows.Forms.DataGridView debug_table;
        private System.Windows.Forms.GroupBox groupBox1;
        private System.Windows.Forms.CheckBox profile_disabled_check_box;
        private System.Windows.Forms.Button xemu_browse_button;
        private System.Windows.Forms.Label label3;
        private System.Windows.Forms.TextBox xemu_path_text_box;
        private System.Windows.Forms.Button xemu_launch_button;
        private System.Windows.Forms.Button theme_toggle_button;
        private System.Windows.Forms.DataGridViewTextBoxColumn asdf_1;
        private System.Windows.Forms.DataGridViewTextBoxColumn debug_index_column;
        private System.Windows.Forms.DataGridViewTextBoxColumn asdf_2;
        private System.Windows.Forms.DataGridViewTextBoxColumn asdf_3;
        private System.Windows.Forms.DataGridViewTextBoxColumn asdf_4;
        private System.Windows.Forms.Button dump_stats_to_binary_button;
        private System.Windows.Forms.CheckBox disable_rendering_check_box;
        private System.Windows.Forms.Label label1;
        private System.Windows.Forms.ComboBox configuration_combo_box;
        private System.Windows.Forms.GroupBox settings_group_box;
        private System.Windows.Forms.TextBox instance_name_text_box;
        private System.Windows.Forms.Label label2;
        private System.Windows.Forms.Button configuration_save_button;
        private System.Windows.Forms.Button new_configuration_button;
        private System.Windows.Forms.Label label5;
        private System.Windows.Forms.TextBox xemu_port_text_box;
        private System.Windows.Forms.Label label4;
        private System.Windows.Forms.TabPage obs_tab_page;
        private System.Windows.Forms.GroupBox groupBox2;
        private System.Windows.Forms.Label label8;
        private System.Windows.Forms.TextBox obs_password_text_box;
        private System.Windows.Forms.Label label7;
        private System.Windows.Forms.TextBox obs_port_text_box;
        private System.Windows.Forms.Label label6;
        private System.Windows.Forms.TextBox obs_host_text_box;
        private System.Windows.Forms.Button obs_connect_button;
        private System.Windows.Forms.Label obs_status_label;
        private System.Windows.Forms.GroupBox groupBox3;
        private System.Windows.Forms.DataGridView obs_scene_link_table;
        private System.Windows.Forms.Button obs_scene_link_refresh_players_button;
        private System.Windows.Forms.Button button1;
        private System.Windows.Forms.Label label10;
        private System.Windows.Forms.TextBox obs_kills_source_text_box;
        private System.Windows.Forms.Label label9;
        private System.Windows.Forms.TextBox obs_accuracy_source_text_box;
        private System.Windows.Forms.DataGridViewComboBoxColumn obs_scene_player_scene_column;
        private System.Windows.Forms.DataGridViewComboBoxColumn obs_scene_player_name_column;
        private System.Windows.Forms.DataGridViewImageColumn column_player_emblem;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_name;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_team;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_score;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_kills;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_deaths;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_player_assists;
        private System.Windows.Forms.DataGridViewTextBoxColumn column_kda;
        private System.Windows.Forms.Label label11;
        private System.Windows.Forms.Label label13;
        private System.Windows.Forms.TextBox websocket_bind_port_text_box;
        private System.Windows.Forms.Label label14;
        private System.Windows.Forms.TextBox websocket_bind_text_box;
        private System.Windows.Forms.Label label12;
        private System.Windows.Forms.LinkLabel websocket_bind_link_label;
        private System.Windows.Forms.TabPage events_tab_page;
        private System.Windows.Forms.RichTextBox game_events_text_box;
        private System.Windows.Forms.TabPage spectator_tab_page;
        private System.Windows.Forms.GroupBox spectator_settings_group_box;
        private System.Windows.Forms.Label spectator_ip_label;
        private System.Windows.Forms.TextBox spectator_ip_text_box;
        private System.Windows.Forms.Label spectator_port_label;
        private System.Windows.Forms.TextBox spectator_port_text_box;
        private System.Windows.Forms.Button spectator_start_button;
        private System.Windows.Forms.Label spectator_status_label;
        private System.Windows.Forms.Label spectator_clients_label;
        private System.Windows.Forms.TextBox spectator_telemetry_text_box;
    }
}

