using System;
using System.Windows.Forms;
using System.IO;
using System.Runtime.InteropServices;
class Study : Form {
    protected override bool ShowWithoutActivation {get{return true;}}
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr CreateWindowEx(int ex,string cls,string text,int style,int x,int y,int w,int h,IntPtr parent,IntPtr menu,IntPtr inst,IntPtr param);
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int m,IntPtr w,IntPtr l);
    string log;
    protected override void WndProc(ref Message m){
       if(m.Msg==273 && log!=null && (int)m.WParam>=100 && (int)m.WParam<=101) File.AppendAllText(log,((int)m.WParam-100).ToString());
       base.WndProc(ref m);
    }
    [STAThread] static void Main(string[] args){
       var f=new Study{Text=args[0],Width=368,Height=165,ShowInTaskbar=false,StartPosition=FormStartPosition.Manual,Left=24,Top=80};
       f.log=args[4];
       for(int i=0;i<2;i++){
          int y=args[0]=="Harbor"?70-i*55:32;
          if(args[0]=="Harbor"){
             IntPtr h=CreateWindowEx(0,"BUTTON",args[i+1],0x50010003,15+i*165,y,134,30,f.Handle,(IntPtr)(100+i),IntPtr.Zero,IntPtr.Zero);
             SendMessage(h,241,(IntPtr)(args[3][i]-48),IntPtr.Zero);
          }else{
             int n=i;
             var b=new CheckBox{FlatStyle=FlatStyle.System,Text=args[i+1],Left=15+i*165,Top=y,Width=135,Checked=args[3][i]=='1'};
             b.CheckedChanged+=(s,e)=>File.AppendAllText(args[4],n.ToString());
             f.Controls.Add(b);
          }
       }
       var timer=new Timer{Interval=210000};
       timer.Tick+=(s,e)=>f.Close();timer.Start();
       Application.Run(f);
    }
}