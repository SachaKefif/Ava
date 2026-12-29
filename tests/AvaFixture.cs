using System;
using System.Windows.Forms;
class AvaFixture : Form {
    protected override bool ShowWithoutActivation { get {return true;} }
    [STAThread] static void Main() {
        var f = new AvaFixture{Text="AvaFixture",Width=280, Height=130, ShowInTaskbar=false};
        var b = new Button{Text="Apercu", Dock=DockStyle.Top};
        b.Click += (s,e) => f.Text="Test termine";
        f.Controls.Add(b);
        var slider = new TrackBar{AccessibleName="Gain",Dock=DockStyle.Bottom,Value=4};
        slider.ValueChanged += (s,e) => f.Text=slider.Value==5?"Test termine":"Autre valeur";
        f.Controls.Add(slider);
        var timer = new Timer{Interval=30000};
        timer.Tick += (s,e)=>f.Close();
        timer.Start();
        Application.Run(f);
    }
}